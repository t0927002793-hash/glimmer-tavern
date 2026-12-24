"""集中設定：所有金鑰只從環境變數或專案根目錄的 .env 讀取。"""

import os
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(os.environ.get("GLIMMER_ROOT") or Path(__file__).resolve().parents[3]).resolve()
DATA_DIR = ROOT / "data"
RECEIPT_DIR = DATA_DIR / "receipts"
TMP_DIR = DATA_DIR / "tmp"
STATIC_DIR = ROOT / "static"
AUDIO_DIR = STATIC_DIR / "audio"
QR_DIR = STATIC_DIR / "qr"

for _directory in (RECEIPT_DIR, TMP_DIR, AUDIO_DIR, QR_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

# 上傳暫存檔不得落到專案以外的系統暫存區
tempfile.tempdir = str(TMP_DIR)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    # 網址未填時依序採用 Render 自動配發的網址、本機；網域未填時取自網址
    domain: str = ""
    next_public_site_url: str = ""
    site_url_override: str = Field(default="", validation_alias="SITE_URL")
    render_external_url: str = ""
    admin_password: str = ""
    jwt_secret: str = ""
    database_url: str = "sqlite:///./data/glimmer.db"

    openai_api_key: str = ""
    gemini_api_key: str = ""
    openai_base_url: str = ""
    openai_vision_model: str = "gemini-3.1-flash-lite"
    openai_fallback_models: str = "gemini-3.5-flash-lite,gemini-flash-lite-latest,gemini-flash-latest"
    openai_timeout_seconds: float = 18.0
    tts_provider: str = "elevenlabs"
    elevenlabs_api_key: str = ""
    voice_id_male: str = "6nHtrY0bdH4FDasnUelr"
    voice_id_female: str = "2Ez8rB0zMaOCQPxh6sZj"
    voice_id_crush: str = "2Ez8rB0zMaOCQPxh6sZj"
    elevenlabs_model_id: str = "eleven_v3"
    elevenlabs_voice_call_model_id: str = "eleven_flash_v2_5"
    voice_call_llm_models: str = "gemini-flash-lite-latest,gemini-2.5-flash-lite,gemini-3.1-flash-lite,gemini-flash-latest"
    elevenlabs_timeout_seconds: float = 45.0
    edge_tts_voice: str = "zh-TW-HsiaoChenNeural"
    openai_tts_model: str = "tts-1"
    openai_tts_voice: str = "nova"
    demo_mode: bool = False

    payment_mode: str = "TWQR_AI"
    pass_daily_limit: int = 10
    free_trial_daily_limit: int | None = None
    free_analyze_per_ip_per_day: int = 3
    lounge_free_messages_per_ip_per_day: int = 5
    support_chat_per_ip_per_day: int = 10
    max_image_upload_mb: int = 5

    twqr_bank_name: str = ""
    twqr_account_last5: str = ""
    twqr_account_name: str = ""
    twqr_image_filename: str = "fubon_twqr.png"
    twqr_image_data_url: str = ""
    twqr_window_before_minutes: int = 10
    twqr_window_after_minutes: int = 1440
    twqr_min_confidence: float = 0.85
    receipt_retention_days: int = 30

    newebpay_env: str = "sandbox"
    newebpay_merchant_id: str = ""
    newebpay_hash_key: str = ""
    newebpay_hash_iv: str = ""
    newebpay_payment_methods: str = "CREDIT,VACC"

    next_public_liff_id: str = ""

    @model_validator(mode="after")
    def _derive_site(self) -> "Settings":
        self.next_public_site_url = (
            self.next_public_site_url
            or self.site_url_override
            or self.render_external_url
            or "http://localhost:3000"
        )
        self.domain = self.domain or urlparse(self.next_public_site_url).hostname or "localhost"
        return self

    @property
    def on_render(self) -> bool:
        return bool(self.render_external_url)

    @property
    def is_local(self) -> bool:
        site_host = urlparse(self.next_public_site_url).hostname
        return self.domain in ("localhost", "127.0.0.1") and site_host in ("localhost", "127.0.0.1")

    @property
    def effective_api_key(self) -> str:
        return (self.openai_api_key or self.gemini_api_key).strip()

    @property
    def effective_base_url(self) -> str:
        return self.openai_base_url.strip()

    @property
    def model_chain(self) -> list[str]:
        raw = [self.openai_vision_model, *self.openai_fallback_models.split(",")]
        seen: list[str] = []
        for item in raw:
            name = item.strip()
            if name and name not in seen:
                seen.append(name)
        return seen or ["gemini-flash-lite-latest"]

    @property
    def voice_call_model_chain(self) -> list[str]:
        raw = [*self.voice_call_llm_models.split(","), *self.model_chain]
        seen: list[str] = []
        for item in raw:
            name = item.strip()
            if name and name not in seen:
                seen.append(name)
        return seen or ["gemini-flash-lite-latest"]

    @property
    def effective_free_trial_daily_limit(self) -> int:
        if self.free_trial_daily_limit is not None:
            return self.free_trial_daily_limit
        return self.free_analyze_per_ip_per_day

    @property
    def site_url(self) -> str:
        return self.next_public_site_url.rstrip("/")

    @property
    def twqr_enabled(self) -> bool:
        return self.payment_mode in ("TWQR_AI", "BOTH")

    @property
    def newebpay_enabled(self) -> bool:
        return self.payment_mode in ("NEWEBPAY", "BOTH")

    @property
    def newebpay_ready(self) -> bool:
        return (
            bool(self.newebpay_merchant_id)
            and len(self.newebpay_hash_key.encode()) == 32
            and len(self.newebpay_hash_iv.encode()) == 16
        )

    @property
    def resolved_database_url(self) -> str:
        url = self.database_url
        if url.startswith("sqlite:///./"):
            return f"sqlite:///{(ROOT / url.removeprefix('sqlite:///./')).as_posix()}"
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url.removeprefix(prefix)
        return url

    def check(self) -> None:
        """啟動檢查：設定錯誤時立即以清楚訊息中止，不帶病上線。"""
        if self.payment_mode not in ("TWQR_AI", "NEWEBPAY", "BOTH"):
            raise RuntimeError("PAYMENT_MODE 只能是 TWQR_AI、NEWEBPAY 或 BOTH")
        if self.newebpay_env not in ("sandbox", "production"):
            raise RuntimeError("NEWEBPAY_ENV 只能是 sandbox 或 production")
        if self.is_local:
            # 本機未填時使用一次性隨機值；重啟後管理員需重新登入
            self.jwt_secret = self.jwt_secret or secrets.token_urlsafe(48)
            return
        if len(self.jwt_secret) < 32:
            raise RuntimeError("正式網域必須設定至少 32 字元的 JWT_SECRET")
        if self.demo_mode:
            raise RuntimeError("DEMO_MODE 只允許在 localhost 使用，正式網域請設為 false")


settings = Settings()
