"""方案價目、冪等入帳與通行證。所有金額只由此處的價目表決定。"""

import secrets
from datetime import timedelta
from enum import Enum
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import REVENUE_OWNER, LedgerEntry, Order, PassUsage, PaymentReceipt, SevenDayPass, WalletAccount, utcnow

TAIPEI = ZoneInfo("Asia/Taipei")
PLANS = {
    "SINGLE_199": {"name": "微光情感對話策略分析報告", "amount": 199},
    "PASS_599": {"name": "微光靈犀伴侶 7 日數位陪伴通行證", "amount": 599},
}
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def random_code(length: int) -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


class SettleResult(str, Enum):
    PAID = "PAID"
    REPLAY = "REPLAY"  # 同一筆付款重複通知，未做任何變更
    DUPLICATE_PAYMENT = "DUPLICATE_PAYMENT"  # 訂單已付清又收到另一筆款項，需退款


class TransactionAlreadyUsed(Exception):
    """同一筆銀行交易已用於其他訂單。"""


def settle_payment(
    db: Session,
    *,
    order_no: str,
    plan_code: str,
    amount: int,
    channel: str,
    payment_ref: str,
    receipt_id: int | None = None,
    txn_fingerprint: str | None = None,
) -> SettleResult:
    """入帳、解鎖與發放通行證在同一個 Transaction 完成；idempotency_key 由 UNIQUE 約束保證只成功一次。"""
    cash_key = f"cash:{channel}:{payment_ref}"
    now = utcnow()
    result = SettleResult.PAID
    try:
        account_id = db.scalar(
            select(WalletAccount.id).where(
                WalletAccount.owner_ref == REVENUE_OWNER, WalletAccount.ledger_type == "CASH_TWD"
            )
        )

        def record(entry_type: str, value: int, key: str) -> LedgerEntry:
            entry = LedgerEntry(
                account_id=account_id,
                ledger_type="CASH_TWD",
                entry_type=entry_type,
                order_no=order_no,
                amount=value,
                idempotency_key=key,
            )
            db.add(entry)
            db.flush()
            return entry

        cash_entry = record("CASH_IN", amount, cash_key)
        db.execute(
            update(WalletAccount)
            .where(WalletAccount.id == account_id)
            .values(balance=WalletAccount.balance + amount)
        )
        if receipt_id is not None:
            db.execute(
                update(PaymentReceipt)
                .where(PaymentReceipt.id == receipt_id)
                .values(status="APPROVED", txn_fingerprint=txn_fingerprint, reviewed_at=now, message="付款已確認")
            )
        unlocked = db.execute(
            update(Order)
            .where(Order.order_no == order_no, Order.status != "PAID")
            .values(status="PAID", plan_code=plan_code, amount=amount, paid_channel=channel, paid_at=now)
        ).rowcount
        if not unlocked:
            cash_entry.entry_type = "DUPLICATE_PAYMENT"
            result = SettleResult.DUPLICATE_PAYMENT
        else:
            record("UNLOCK", 0, f"unlock:{order_no}")
            if plan_code == "PASS_599":
                new_pass = SevenDayPass(
                    code="GLIMMER-" + "-".join(random_code(4) for _ in range(4)),
                    source_order_no=order_no,
                    starts_at=now,
                    expires_at=now + timedelta(days=7),
                )
                db.add(new_pass)
                db.flush()
                db.execute(update(Order).where(Order.order_no == order_no).values(pass_id=new_pass.id))
                record("PASS_ISSUED", 0, f"pass:{order_no}")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        db.expire_all()
        if db.scalar(select(LedgerEntry.id).where(LedgerEntry.idempotency_key == cash_key)):
            return SettleResult.REPLAY
        if txn_fingerprint and db.scalar(
            select(PaymentReceipt.id).where(PaymentReceipt.txn_fingerprint == txn_fingerprint)
        ):
            raise TransactionAlreadyUsed from exc
        raise
    db.expire_all()
    return result


def verify_active_pass(db: Session, code: str) -> SevenDayPass:
    """驗證 7 日通行證是否有效（不扣截圖分析每日次數，供微醺包廂無限暢聊使用）。"""
    active = db.scalar(select(SevenDayPass).where(SevenDayPass.code == code.strip().upper()))
    if active is None:
        raise HTTPException(403, "通行證代碼不正確")
    if active.expires_at <= utcnow():
        raise HTTPException(403, "通行證已到期")
    return active


def reserve_pass_usage(db: Session, code: str) -> tuple[SevenDayPass, PassUsage]:
    """驗證通行證並先占用一次額度；分析失敗時由呼叫端刪除該筆用量歸還。"""
    active = db.scalar(select(SevenDayPass).where(SevenDayPass.code == code.strip().upper()))
    if active is None:
        raise HTTPException(403, "通行證代碼不正確")
    if active.expires_at <= utcnow():
        raise HTTPException(403, "通行證已到期")
    today = utcnow().astimezone(TAIPEI).date().isoformat()
    for _ in range(10):
        used, last = db.execute(
            select(func.count(), func.coalesce(func.max(PassUsage.seq), 0)).where(
                PassUsage.pass_id == active.id, PassUsage.usage_date == today
            )
        ).one()
        if used >= settings.pass_daily_limit:
            raise HTTPException(429, f"今日 {settings.pass_daily_limit} 次額度已用完，明天再來坐坐")
        usage = PassUsage(pass_id=active.id, usage_date=today, seq=last + 1)
        db.add(usage)
        try:
            db.commit()
            return active, usage
        except IntegrityError:
            db.rollback()
    raise HTTPException(503, "目前使用人數較多，請稍後再試")
