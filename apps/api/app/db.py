"""資料模型。PostgreSQL 結構以 supabase/migrations 為準，SQLite 由此處自動建立。"""

from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import ROOT, settings

MIGRATION_FILE = ROOT / "supabase" / "migrations" / "001_init_glimmer_tavern.sql"
REVENUE_OWNER = "merchant:revenue"
JsonType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """SQLite 不保存時區，統一以 UTC 寫入並在讀出時補回時區。"""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(timezone.utc) if value else None

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime(), dict: JsonType}


class SevenDayPass(Base):
    __tablename__ = "seven_day_passes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    source_order_no: Mapped[str] = mapped_column(String(32), unique=True)
    starts_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class PassUsage(Base):
    """每日用量；(pass_id, usage_date, seq) 唯一，並發請求無法突破上限。"""

    __tablename__ = "pass_usages"
    __table_args__ = (UniqueConstraint("pass_id", "usage_date", "seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pass_id: Mapped[int] = mapped_column(ForeignKey("seven_day_passes.id"))
    usage_date: Mapped[str] = mapped_column(String(10))
    seq: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Order(Base):
    __tablename__ = "analysis_orders"

    order_no: Mapped[str] = mapped_column(String(32), primary_key=True)
    access_token_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="PENDING")  # PENDING / PENDING_MANUAL / PAID
    plan_code: Mapped[str | None] = mapped_column(String(20))
    amount: Mapped[int | None]
    analysis: Mapped[dict]
    line_user_id: Mapped[str | None] = mapped_column(String(64))
    pass_id: Mapped[int | None] = mapped_column(ForeignKey("seven_day_passes.id"), index=True)
    paid_channel: Mapped[str | None] = mapped_column(String(20))
    paid_at: Mapped[datetime | None]
    consent_at: Mapped[datetime | None]
    consent_version: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class NewebPayAttempt(Base):
    """每次前往藍新付款的快照；入帳時以當時的方案與金額核對，不受事後切換方案影響。"""

    __tablename__ = "newebpay_attempts"

    merchant_order_no: Mapped[str] = mapped_column(String(30), primary_key=True)
    order_no: Mapped[str] = mapped_column(ForeignKey("analysis_orders.order_no"), index=True)
    plan_code: Mapped[str] = mapped_column(String(20))
    amount: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class PaymentReceipt(Base):
    __tablename__ = "payment_receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_no: Mapped[str] = mapped_column(ForeignKey("analysis_orders.order_no"), index=True)
    image_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    # 核准時才寫入：同一筆銀行交易換一張截圖也無法再次入帳
    txn_fingerprint: Mapped[str | None] = mapped_column(String(128), unique=True)
    txn_time: Mapped[datetime | None]
    plan_code: Mapped[str] = mapped_column(String(20))
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="PROCESSING")
    message: Mapped[str | None] = mapped_column(Text)
    ai_result: Mapped[dict | None]
    image_filename: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    reviewed_at: Mapped[datetime | None]


class WalletAccount(Base):
    __tablename__ = "wallet_accounts"
    __table_args__ = (UniqueConstraint("owner_ref", "ledger_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_ref: Mapped[str] = mapped_column(String(80))
    ledger_type: Mapped[str] = mapped_column(String(20))  # CASH_TWD / GLIMMER_COIN
    balance: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class LedgerEntry(Base):
    __tablename__ = "wallet_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wallet_accounts.id"))
    ledger_type: Mapped[str] = mapped_column(String(20))
    entry_type: Mapped[str] = mapped_column(String(30))
    order_no: Mapped[str | None] = mapped_column(String(32), index=True)
    amount: Mapped[int]
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class CompanionMemory(Base):
    """第二階段 AI 長期記憶預留表。"""

    __tablename__ = "companion_memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_ref: Mapped[str] = mapped_column(String(80), index=True)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AppSetting(Base):
    """可由管理後台修改、需跨重啟保留的設定。"""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class IpDailyUsage(Base):
    """單一 IP 每日免費試算次數，跨 worker 與重啟共享（防刷爆帳單）。"""

    __tablename__ = "ip_daily_usages"
    __table_args__ = (UniqueConstraint("ip_hash", "usage_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ip_hash: Mapped[str] = mapped_column(String(64), index=True)
    usage_date: Mapped[str] = mapped_column(String(10))
    count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)



class EarlyBirdWaitlist(Base):
    """藍新金流開通前之早鳥 NT$99 半價候補名單（同 IP 限填 3 次）。"""

    __tablename__ = "early_bird_waitlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    contact: Mapped[str] = mapped_column(String(160))
    order_no: Mapped[str | None] = mapped_column(String(32), nullable=True)
    plan_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ip_hash: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)



class UserMemory(Base):
    """VIP 熟客記憶保險箱：跨對話與通行證延續專屬稱呼、習慣、心事與角色私密筆記。"""

    __tablename__ = "user_memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(80), index=True)
    pass_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(24), default="bartender", index=True)
    preferred_nickname: Mapped[str] = mapped_column(String(60), default="")
    habits_and_preferences: Mapped[dict] = mapped_column(default=dict)
    life_context_and_events: Mapped[dict] = mapped_column(default=dict)
    emotional_triggers: Mapped[dict] = mapped_column(default=dict)
    memory_notes: Mapped[dict] = mapped_column(default=dict)
    last_chat_summary: Mapped[str] = mapped_column(Text, default="")
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


_url = settings.resolved_database_url
is_sqlite = _url.startswith("sqlite")
engine = create_engine(
    _url,
    pool_pre_ping=True,
    # prepare_threshold=None：相容 Supabase transaction pooler
    connect_args={"timeout": 15, "check_same_thread": False} if is_sqlite else {"prepare_threshold": None},
)

if is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(connection, _record):
        # 不使用 WAL：Docker Desktop 掛載 Windows 目錄時，其共享記憶體檔並不可靠
        connection.execute("PRAGMA foreign_keys=ON")


SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def init_db() -> None:
    if is_sqlite:
        Base.metadata.create_all(engine)
    elif set(Base.metadata.tables) - set(inspect(engine).get_table_names()):
        # 缺任何一張表就執行可重複套用的 migration（含 RLS），避免由 ORM 建出未受 RLS 保護的表
        with engine.begin() as connection:
            connection.exec_driver_sql(MIGRATION_FILE.read_text(encoding="utf-8"))
        Base.metadata.create_all(engine, checkfirst=True)
    with SessionLocal() as session:
        exists = session.scalar(select(WalletAccount.id).where(WalletAccount.owner_ref == REVENUE_OWNER))
        if not exists:
            session.add(WalletAccount(owner_ref=REVENUE_OWNER, ledger_type="CASH_TWD"))
            session.commit()
