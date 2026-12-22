"""付費內容真鎖定、權限、通行證與語音。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import ai
from app.config import Settings, settings
from app.db import Order, SessionLocal, SevenDayPass, utcnow
from app.ledger import reserve_pass_usage

from .conftest import png, receipt

PAID_FIELDS = (
    "overview", "subtext_cards", "true_concerns", "signal", "signal_reason",
    "reply_gentle", "reply_playful", "reply_direct", "voice_script", "context_summary",
)  # fmt: skip


def paid_strings(value) -> list[str]:
    if isinstance(value, dict):
        return [text for item in value.values() for text in paid_strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in paid_strings(item)]
    return [value]


def assert_locked(response):
    dumped = ai.DEMO_ANALYSIS.model_dump(mode="json")
    for field in PAID_FIELDS:
        assert field not in response.text
        for text in paid_strings(dumped[field]):
            # 四字以內是截圖原句（例如「你呢」），免費診斷本來就可能引用
            assert len(text) <= 4 or text not in response.text
    assert "audio" not in response.text and ".mp3" not in response.text
    assert "report" not in response.json().get("order", response.json())


def test_health(client):
    assert client.get("/health").json() == client.get("/api/health").json() == {"status": "ok"}


def test_unpaid_responses_never_contain_paid_content(client, new_order, upload_receipt):
    assert_locked(client.post("/api/v1/analyze", files=[("images", ("a.png", png(), "image/png"))]))
    order_no, headers = new_order()
    assert_locked(client.get(f"/api/v1/orders/{order_no}", headers=headers))
    assert_locked(upload_receipt(order_no, headers, receipt(confidence=0.5)))
    assert_locked(client.get(f"/api/v1/orders/{order_no}", headers=headers))
    assert client.post(f"/api/v1/orders/{order_no}/tts", headers=headers).status_code == 402


def test_order_requires_its_own_token(client, new_order):
    order_no, _ = new_order()
    _, other = new_order()
    for headers in ({}, {"X-Access-Token": "guess"}, other):
        assert client.get(f"/api/v1/orders/{order_no}", headers=headers).status_code == 404
        assert client.post(f"/api/v1/orders/{order_no}/tts", headers=headers).status_code == 404


def test_checkout_uses_server_price_and_requires_consent(client, new_order):
    order_no, headers = new_order(plan=None)
    url = f"/api/v1/orders/{order_no}/checkout"
    body = {"plan_code": "SINGLE_199", "agree_terms": False}
    assert client.post(url, json=body, headers=headers).status_code == 400
    response = client.post(
        url, json={**body, "agree_terms": True, "amount": 1, "isPaid": True}, headers=headers
    ).json()
    assert response["amount"] == 199
    assert client.post(url, json={"plan_code": "FREE", "agree_terms": True}, headers=headers).status_code == 422


def test_missing_qr_image_is_handled(client, new_order):
    order_no, headers = new_order(plan=None)
    body = {"plan_code": "SINGLE_199", "agree_terms": True}
    response = client.post(f"/api/v1/orders/{order_no}/checkout", json=body, headers=headers)
    assert response.json()["twqr"]["image_url"] is None
    assert client.get("/static/qr/fubon_twqr.png").status_code == 404


@pytest.mark.parametrize(
    ("files", "status"),
    [
        ([("images", ("a.png", b"not an image", "image/png"))], 415),
        ([("images", ("a.png", b"\x89PNG" + bytes(5 * 1024 * 1024), "image/png"))], 413),
        ([("images", (f"{i}.png", png(), "image/png")) for i in range(4)], 400),
    ],
)
def test_upload_limits(client, files, status):
    assert client.post("/api/v1/analyze", files=files).status_code == status


def test_tts_is_cached_and_audio_url_is_signed(client, new_order, upload_receipt, monkeypatch):
    calls = []
    monkeypatch.setattr(ai, "synthesize_speech", lambda script: calls.append(script) or b"mp3-bytes")
    order_no, headers = new_order()
    assert upload_receipt(order_no, headers, receipt()).json()["result"] == "APPROVED"

    with ThreadPoolExecutor(4) as pool:
        replies = list(pool.map(lambda _: client.post(f"/api/v1/orders/{order_no}/tts", headers=headers), range(4)))
    assert [reply.status_code for reply in replies] == [200] * 4
    assert len(calls) == 1

    url = replies[0].json()["audio_url"]
    assert client.get(url).content == b"mp3-bytes"
    assert client.get(url[:-1] + ("0" if url[-1] != "0" else "1")).status_code == 403
    assert client.get(url.replace("expires=", "expires=9")).status_code == 403
    assert client.get(f"/static/audio/{order_no}.mp3").status_code == 404


def test_pass_purchase_redeem_and_daily_limit(client, new_order, upload_receipt, monkeypatch):
    order_no, headers = new_order("PASS_599")
    issued = upload_receipt(order_no, headers, receipt(amount=599)).json()["order"]["pass"]

    seen = []
    monkeypatch.setattr(ai, "analyze_chat", lambda *args: seen.append(args[3]) or ai.DEMO_ANALYSIS)

    def redeem(code):
        return client.post(
            "/api/v1/analyze", data={"pass_code": code}, files=[("images", ("a.png", png(), "image/png"))]
        )

    assert redeem("GLIMMER-AAAA-AAAA-AAAA-AAAA").status_code == 403
    first = redeem(issued["code"].lower()).json()["order"]
    assert first["status"] == "PAID" and len(first["report"]["replies"]) == 3
    assert "pass" not in first
    assert seen[0] == [ai.DEMO_ANALYSIS.context_summary]  # 延續購買時那次分析的脈絡

    def failing(*_args):
        raise HTTPException(502, "忙碌")

    monkeypatch.setattr(ai, "analyze_chat", failing)
    assert redeem(issued["code"]).status_code == 502  # 失敗不扣次數
    monkeypatch.setattr(ai, "analyze_chat", lambda *args: ai.DEMO_ANALYSIS)
    assert [redeem(issued["code"]).status_code for _ in range(3)] == [200, 200, 429]


def test_expired_pass_is_rejected(client, new_order, upload_receipt, db):
    order_no, headers = new_order("PASS_599")
    code = upload_receipt(order_no, headers, receipt(amount=599)).json()["order"]["pass"]["code"]
    db.scalar(select(SevenDayPass).where(SevenDayPass.code == code)).expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    response = client.post(
        "/api/v1/analyze", data={"pass_code": code}, files=[("images", ("a.png", png(), "image/png"))]
    )
    assert response.status_code == 403


def test_concurrent_redemption_cannot_exceed_limit(client, new_order, upload_receipt):
    order_no, headers = new_order("PASS_599")
    code = upload_receipt(order_no, headers, receipt(amount=599)).json()["order"]["pass"]["code"]

    def reserve(_):
        with SessionLocal() as session:
            try:
                reserve_pass_usage(session, code)
                return True
            except HTTPException:
                return False

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(reserve, range(16))) == settings.pass_daily_limit


def test_free_analysis_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "free_analyze_per_ip_per_day", 2)
    codes = [
        client.post("/api/v1/analyze", files=[("images", ("a.png", png(), "image/png"))]).status_code
        for _ in range(3)
    ]
    assert codes == [200, 200, 429]


def test_token_is_stored_hashed(new_order, db):
    order_no, headers = new_order()
    assert db.get(Order, order_no).access_token_hash != headers["X-Access-Token"]


def test_production_configuration_is_enforced():
    base = {"_env_file": None, "domain": "example.com", "next_public_site_url": "https://example.com"}
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings(**base, jwt_secret="short").check()
    with pytest.raises(RuntimeError, match="DEMO_MODE"):
        Settings(**base, jwt_secret="x" * 32, demo_mode=True).check()
    Settings(**base, jwt_secret="x" * 32, demo_mode=False).check()
