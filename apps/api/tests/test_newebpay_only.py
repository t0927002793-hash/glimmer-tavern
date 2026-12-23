"""全面改走藍新金流：金鑰未填時結帳仍回 200、不外露私人收款碼、收款碼可徹底刪除。"""

import base64

from app import qr_image
from app.config import settings
from app.db import AppSetting
from app.main import NEWEBPAY_PENDING_MESSAGE

from .conftest import png

QR_URL = "/api/v1/payments/twqr/qr-image"
PRIVATE_MARKERS = ("富邦", "77981", "TWQR", "李＊澄", "戶名", "qr-image")


def newebpay_only(monkeypatch, *, ready: bool):
    monkeypatch.setattr(settings, "payment_mode", "NEWEBPAY")
    monkeypatch.setattr(settings, "twqr_bank_name", "台北富邦銀行（012）前鎮分行")
    monkeypatch.setattr(settings, "twqr_account_last5", "77981")
    monkeypatch.setattr(settings, "twqr_account_name", "李＊澄（與本站營運者同名帳戶）")
    if not ready:
        monkeypatch.setattr(settings, "newebpay_merchant_id", "")
        monkeypatch.setattr(settings, "newebpay_hash_key", "")
        monkeypatch.setattr(settings, "newebpay_hash_iv", "")


def store_qr(db):
    db.merge(AppSetting(key=qr_image.SETTING_KEY, value="data:image/png;base64," + base64.b64encode(png()).decode()))
    db.commit()


def checkout(client):
    created = client.post("/api/v1/analyze", files=[("images", ("chat.png", png(), "image/png"))]).json()
    return client.post(
        f"/api/v1/orders/{created['order']['order_no']}/checkout",
        json={"plan_code": "PASS_599", "agree_terms": True},
        headers={"X-Access-Token": created["access_token"]},
    )


def test_checkout_without_keys_returns_pending_message(client, db, monkeypatch):
    newebpay_only(monkeypatch, ready=False)
    store_qr(db)
    response = checkout(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "NEWEBPAY"
    assert body["newebpay_ready"] is False and body["newebpay"] is False
    assert body["twqr"] is None
    assert body["status_message"] == NEWEBPAY_PENDING_MESSAGE
    assert "金流通道開通作業中" in body["status_message"]
    assert not any(marker in response.text for marker in PRIVATE_MARKERS)


def test_checkout_with_keys_is_ready(client, monkeypatch):
    newebpay_only(monkeypatch, ready=True)
    body = checkout(client).json()
    assert body["newebpay"] is True and body["newebpay_ready"] is True
    assert body["twqr"] is None and "status_message" not in body


def test_qr_image_hidden_and_deleted_in_newebpay_mode(client, db, monkeypatch):
    newebpay_only(monkeypatch, ready=False)
    store_qr(db)
    assert client.get(QR_URL).status_code == 404
    assert client.delete("/api/v1/admin/twqr/qr-image").status_code == 401
    assert client.post("/api/v1/admin/login", json={"password": "test-admin-password"}).status_code == 200
    deleted = client.delete("/api/v1/admin/twqr/qr-image")
    assert deleted.status_code == 200 and deleted.json()["removed"] is True
    db.expire_all()
    assert db.get(AppSetting, qr_image.SETTING_KEY) is None
    assert client.delete("/api/v1/admin/twqr/qr-image").json()["removed"] is False
    assert client.get(QR_URL).status_code == 404
    client.cookies.clear()


def test_newebpay_callbacks_without_keys_do_not_500(client, monkeypatch):
    newebpay_only(monkeypatch, ready=False)
    notify = client.post("/api/v1/payments/newebpay/notify", data={})
    assert notify.status_code == 422
    notify = client.post("/api/v1/payments/newebpay/notify", data={"TradeInfo": "00", "TradeSha": "00"})
    assert notify.status_code == 503
    returned = client.post("/api/v1/payments/newebpay/return", data={}, follow_redirects=False)
    assert returned.status_code == 303 and returned.headers["location"].endswith("/app?payment=failed")


def test_site_url_env_is_used_for_callbacks(monkeypatch):
    from app.config import Settings

    monkeypatch.delenv("NEXT_PUBLIC_SITE_URL", raising=False)
    monkeypatch.setenv("SITE_URL", "https://glimmer-tavern.onrender.com/")
    assert Settings(_env_file=None).site_url == "https://glimmer-tavern.onrender.com"
