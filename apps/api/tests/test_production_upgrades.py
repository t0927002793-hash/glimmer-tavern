"""正式上線升級驗證：每 IP 每日限流、圖片大小限制、429 重試、edge-tts 簽章音檔、/admin 帳本匯出。"""

import io

import httpx
from openai import APIStatusError, RateLimitError
from PIL import Image

from app import ai
from app.config import settings


def _png_bytes(width: int = 8, height: int = 8) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(24, 24, 32)).save(buf, format="PNG")
    return buf.getvalue()


def _login_admin(client) -> None:
    res = client.post("/api/v1/admin/login", json={"password": settings.admin_password})
    assert res.status_code == 200


def test_per_ip_daily_free_trial_limit_db_backed(client, monkeypatch):
    monkeypatch.setattr(settings, "free_trial_daily_limit", 3)
    monkeypatch.setattr(settings, "render_external_url", "https://glimmer-tavern.onrender.com")
    png = _png_bytes()
    headers_a = {"X-Forwarded-For": "203.0.113.10, 10.0.0.1"}
    headers_b = {"X-Forwarded-For": "203.0.113.20"}

    for i in range(3):
        r = client.post("/api/v1/analyze", files=[("images", (f"c{i}.png", png, "image/png"))], headers=headers_a)
        assert r.status_code == 200, r.text

    # 第 4 次必須被擋下（HTTP 429）
    r4 = client.post("/api/v1/analyze", files=[("images", ("c4.png", png, "image/png"))], headers=headers_a)
    assert r4.status_code == 429
    assert "每日 3 次" in r4.json()["detail"]

    # 不同 IP 仍有獨立額度
    rb = client.post("/api/v1/analyze", files=[("images", ("b1.png", png, "image/png"))], headers=headers_b)
    assert rb.status_code == 200


def test_image_upload_size_limit_413(client, monkeypatch):
    monkeypatch.setattr(settings, "max_image_upload_mb", 5)
    oversized = b"\x89PNG\r\n\x1a\n" + (b"0" * (5 * 1024 * 1024 + 1024))
    r = client.post("/api/v1/analyze", files=[("images", ("big.png", oversized, "image/png"))])
    assert r.status_code == 413
    assert "5MB" in r.json()["detail"]


def test_ai_429_and_503_exponential_backoff_retry(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(ai.time, "sleep", lambda d: sleeps.append(d))
    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
    resp_429 = httpx.Response(429, request=req)
    resp_503 = httpx.Response(503, request=req)

    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RateLimitError("rate limited", response=resp_429, body=None)
        if attempts["n"] == 2:
            raise APIStatusError("unavailable", response=resp_503, body=None)
        return "OK"

    assert ai._call_with_retry(flaky, max_retries=3, base_delay=1.0) == "OK"
    assert attempts["n"] == 3
    assert len(sleeps) == 2
    assert sleeps[1] > sleeps[0]


def test_edge_tts_mp3_and_signed_audio_url(client, monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", False)
    monkeypatch.setattr(settings, "tts_provider", "edge")
    monkeypatch.setattr(settings, "edge_tts_voice", "zh-TW-HsiaoChenNeural")

    fake_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + (b"\xff\xfb\x90\x00" * 64)

    async def fake_edge(script: str, voice: str) -> bytes:
        assert voice == "zh-TW-HsiaoChenNeural"
        assert len(script) > 0
        return fake_mp3

    monkeypatch.setattr(ai, "_edge_tts_bytes", fake_edge)

    png = _png_bytes()
    created = client.post("/api/v1/analyze", files=[("images", ("chat.png", png, "image/png"))]).json()
    order_no = created["order"]["order_no"]
    token = created["access_token"]

    from app.db import Order, SessionLocal
    with SessionLocal() as db:
        order = db.get(Order, order_no)
        order.status = "PAID"
        db.commit()

    tts_res = client.post(f"/api/v1/orders/{order_no}/tts", headers={"X-Access-Token": token})
    assert tts_res.status_code == 200
    audio_url = tts_res.json()["audio_url"]
    assert "expires=" in audio_url and "signature=" in audio_url

    audio_res = client.get(audio_url)
    assert audio_res.status_code == 200
    assert audio_res.headers["content-type"].startswith("audio/mpeg")
    assert audio_res.content == fake_mp3


def test_admin_export_json_and_csv(client, monkeypatch):
    assert client.get("/api/v1/admin/export/json").status_code == 401
    assert client.get("/api/v1/admin/export/csv").status_code == 401

    png = _png_bytes()
    created = client.post("/api/v1/analyze", files=[("images", ("chat.png", png, "image/png"))]).json()
    order_no = created["order"]["order_no"]

    _login_admin(client)
    j_res = client.get("/api/v1/admin/export/json")
    assert j_res.status_code == 200
    j_data = j_res.json()
    assert any(o["order_no"] == order_no for o in j_data["orders"])
    assert "summary" in j_data and "ledger_entries" in j_data

    c_res = client.get("/api/v1/admin/export/csv")
    assert c_res.status_code == 200
    assert c_res.content.startswith(b"\xef\xbb\xbf")
    csv_text = c_res.content.decode("utf-8-sig")
    assert "訂單編號" in csv_text
    assert order_no in csv_text


def test_twqr_panel_includes_account_name(client, monkeypatch):
    monkeypatch.setattr(settings, "twqr_bank_name", "台北富邦銀行（012）前鎮分行")
    monkeypatch.setattr(settings, "twqr_account_last5", "77981")
    monkeypatch.setattr(settings, "twqr_account_name", "李＊澄（與本站營運者同名帳戶）")

    png = _png_bytes()
    created = client.post("/api/v1/analyze", files=[("images", ("chat.png", png, "image/png"))]).json()
    order_no = created["order"]["order_no"]
    token = created["access_token"]

    co = client.post(
        f"/api/v1/orders/{order_no}/checkout",
        json={"plan_code": "SINGLE_199", "agree_terms": True},
        headers={"X-Access-Token": token},
    )
    assert co.status_code == 200
    twqr_info = co.json()["twqr"]
    assert twqr_info["bank_name"] == "台北富邦銀行（012）前鎮分行"
    assert twqr_info["account_last5"] == "77981"
    assert twqr_info["account_name"] == "李＊澄（與本站營運者同名帳戶）"


def test_elevenlabs_tts_provider_and_tag_stripping(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", False)
    monkeypatch.setattr(settings, "tts_provider", "elevenlabs")
    monkeypatch.setattr(settings, "elevenlabs_api_key", "sk_test_dummy")
    monkeypatch.setattr(settings, "voice_id_male", "E8c1bekb52tdh7tvpKVK")
    monkeypatch.setattr(settings, "voice_id_female", "iCrb0E1mQG2baVhfLIGF")

    captured: list[tuple[str, str, str]] = []

    def fake_eleven(script: str, voice_id: str, model_id: str) -> bytes:
        captured.append((script, voice_id, model_id))
        return b"ID3-eleven-mp3"

    monkeypatch.setattr(ai, "_elevenlabs_tts_bytes", fake_eleven)
    monkeypatch.setattr(settings, "elevenlabs_model_id", "eleven_v3")
    out_m = ai.synthesize_speech("[sighs] 欸……先別急", gender="male")
    out_f = ai.synthesize_speech("[chuckles] 嗯……聽話嘛", gender="female")
    assert out_m == b"ID3-eleven-mp3" and out_f == b"ID3-eleven-mp3"
    assert captured[0][1] == "E8c1bekb52tdh7tvpKVK" and captured[0][2] == "eleven_v3"
    assert captured[1][1] == "iCrb0E1mQG2baVhfLIGF" and captured[1][2] == "eleven_v3"
    assert ai._strip_audio_tags("[sighs] 欸…… [chuckles] 先停一下") == "欸…… 先停一下"
