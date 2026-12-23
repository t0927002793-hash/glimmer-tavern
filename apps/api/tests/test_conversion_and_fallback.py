"""測試：模型自動降級備援、未付款毛玻璃回訊防偷看、早鳥 NT$99 候補名單與 CSV 匯出。"""

import codecs
import io
import json

import httpx
from openai import APIStatusError, APITimeoutError
from PIL import Image

from app import ai
from app.config import settings


def _make_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 120), (30, 20, 15)).save(buf, format="PNG")
    return buf.getvalue()


def _login_admin(client):
    res = client.post("/api/v1/admin/login", json={"password": settings.admin_password})
    assert res.status_code == 200


def test_model_fallback_switches_on_503_and_timeout(client, monkeypatch):
    monkeypatch.setattr(settings, "openai_vision_model", "primary-model")
    monkeypatch.setattr(settings, "openai_fallback_models", "fallback-lite-1,fallback-lite-2")
    monkeypatch.setattr(ai.time, "sleep", lambda _: None)

    tried: list[str] = []

    def fake_call(model_name: str) -> str:
        tried.append(model_name)
        req = httpx.Request("POST", "https://example.com/v1/chat/completions")
        if model_name == "primary-model":
            resp = httpx.Response(503, request=req)
            raise APIStatusError("high demand", response=resp, body=None)
        if model_name == "fallback-lite-1":
            raise APITimeoutError(request=req)
        return "ok-from-fallback-2"

    result = ai._call_with_fallback(fake_call)
    assert result == "ok-from-fallback-2"
    assert tried == ["primary-model", "fallback-lite-1", "fallback-lite-2"]


def test_unpaid_preview_never_leaks_full_reply_tail(client):
    res = client.post(
        "/api/v1/analyze",
        files={"images": ("chat.png", _make_png(), "image/png")},
        data={"relationship": "曖昧對象", "question": "這句什麼意思"},
    )
    assert res.status_code == 200
    payload = res.json()
    order = payload["order"]
    assert order["status"] == "PENDING"
    assert "report" not in order

    preview = order["preview"]
    assert preview["power_dynamic"]
    assert "⚠️ 警告" in preview["fatal_minefield"]

    rp = preview["reply_previews"]
    assert len(rp) == 3
    assert [item["style"] for item in rp] == ["溫柔推進", "欲擒故縱", "幽默台階"]

    raw_json = json.dumps(payload, ensure_ascii=False)
    for item, real_reply in zip(
        rp,
        [
            ai.DEMO_ANALYSIS.reply_gentle.message,
            ai.DEMO_ANALYSIS.reply_playful.message,
            ai.DEMO_ANALYSIS.reply_direct.message,
        ],
    ):
        assert 1 <= len(item["prefix"]) <= 8
        assert real_reply.startswith(item["prefix"])
        # 真實後半句絕對不可出現在未付款 JSON 裡
        assert real_reply[10:] not in raw_json


def test_waitlist_ip_limit_dedup_and_admin_csv(client):
    # 未登入不可看名單
    assert client.get("/api/v1/admin/waitlist").status_code == 401
    assert client.get("/api/v1/admin/waitlist/export.csv").status_code == 401

    # 同 IP 前 3 筆成功
    for idx in range(1, 4):
        r = client.post(
            "/api/v1/waitlist",
            json={"contact": f"user{idx}@example.com", "order_no": f"GT20261223-TEST0{idx}", "plan_code": "SINGLE_199"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert body["already_registered"] is False

    # 重複帳號回 200 且不重複新增
    dup = client.post("/api/v1/waitlist", json={"contact": "USER1@example.com"})
    assert dup.status_code == 200
    assert dup.json()["already_registered"] is True

    # 同 IP 第 4 筆新帳號回 429
    r4 = client.post("/api/v1/waitlist", json={"contact": "user4@example.com"})
    assert r4.status_code == 429

    # 管理員查看與匯出 UTF-8 BOM CSV
    _login_admin(client)
    wl = client.get("/api/v1/admin/waitlist")
    assert wl.status_code == 200
    wl_data = wl.json()
    assert wl_data["total"] == 3
    assert len(wl_data["items"]) == 3

    csv_res = client.get("/api/v1/admin/waitlist/export.csv")
    assert csv_res.status_code == 200
    assert csv_res.content.startswith(codecs.BOM_UTF8)
    text = csv_res.content.decode("utf-8-sig")
    assert "user1@example.com" in text
    assert "user3@example.com" in text
    assert "user4@example.com" not in text
