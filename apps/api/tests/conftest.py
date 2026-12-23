"""測試使用專案內獨立目錄，不讀取真實 .env，也不呼叫外部服務。"""

import io
import itertools
import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEST_ROOT = PROJECT_ROOT / ".cache" / "test-root"
shutil.rmtree(TEST_ROOT, ignore_errors=True)
TEST_ROOT.mkdir(parents=True)
os.environ["GLIMMER_ROOT"] = str(TEST_ROOT)
# TEST_DATABASE_URL 可指定 PostgreSQL，驗證 migration 與 ORM 一致
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite:///./data/test.db")
shutil.copytree(PROJECT_ROOT / "supabase", TEST_ROOT / "supabase")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app import ai, elevenlabs_quota, main, security  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.ledger import TAIPEI  # noqa: E402

_colors = itertools.count(1)


def png() -> bytes:
    """每次產生內容不同的有效 PNG。"""
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), next(_colors)).save(buffer, "PNG")
    return buffer.getvalue()


def receipt(**overrides) -> ai.ReceiptReading:
    values = {
        "is_transfer_receipt": True,
        "transaction_success": True,
        "amount": 199,
        "payee_account_digits": "12345",
        "payee_name": "李○澄",
        "transaction_time": (datetime.now(TAIPEI) + timedelta(seconds=next(_colors) % 300)).isoformat(
            timespec="seconds"
        ),
        "transaction_ref": f"FB2026{next(_colors):08d}",
        "signs_of_editing": False,
        "confidence": 0.97,
    }
    return ai.ReceiptReading(**{**values, **overrides})


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    values = {
        "domain": "localhost",
        "next_public_site_url": "http://localhost:3000",
        "admin_password": "test-admin-password",
        "jwt_secret": "t" * 48,
        "payment_mode": "BOTH",
        "twqr_account_last5": "12345",
        "twqr_account_name": "李測澄",
        "newebpay_merchant_id": "MS100000001",
        "newebpay_hash_key": "k" * 32,
        "newebpay_hash_iv": "v" * 16,
        "openai_api_key": "",
        "demo_mode": False,
        "pass_daily_limit": 3,
        "free_analyze_per_ip_per_day": 1000,
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(ai, "analyze_chat", lambda *args: ai.DEMO_ANALYSIS)
    security.limiter.clear()
    elevenlabs_quota.reset_state()
    shutil.rmtree(Path(os.environ['GLIMMER_ROOT']) / 'data' / 'audio', ignore_errors=True)
    with SessionLocal() as _db:
        from app.db import IpDailyUsage
        _db.query(IpDailyUsage).delete()
        _db.commit()


@pytest.fixture(scope="session")
def _app():
    with TestClient(main.app) as client:
        yield client
    engine.dispose()


@pytest.fixture
def client(_app):
    _app.cookies.clear()
    return _app


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def new_order(client):
    """建立訂單；plan 有值時同時完成同意條款與結帳。"""

    def create(plan: str | None = "SINGLE_199"):
        response = client.post("/api/v1/analyze", files=[("images", ("chat.png", png(), "image/png"))])
        assert response.status_code == 200, response.text
        body = response.json()
        order_no, headers = body["order"]["order_no"], {"X-Access-Token": body["access_token"]}
        if plan:
            paid = client.post(
                f"/api/v1/orders/{order_no}/checkout", json={"plan_code": plan, "agree_terms": True}, headers=headers
            )
            assert paid.status_code == 200, paid.text
        return order_no, headers

    return create


@pytest.fixture
def upload_receipt(client, monkeypatch):
    def upload(order_no, headers, reading, image=None):
        monkeypatch.setattr(ai, "read_receipt", lambda _image: reading)
        return client.post(
            "/api/v1/payments/twqr/verify",
            data={"order_no": order_no},
            files={"image": ("receipt.png", image or png(), "image/png")},
            headers=headers,
        )

    return upload
