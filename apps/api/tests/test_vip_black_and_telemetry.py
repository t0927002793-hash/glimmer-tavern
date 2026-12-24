"""永久 VIP 黑卡、每日 20 回合語音額度（台北 00:00 重置）與封測觀察統計。"""

import json
from datetime import datetime, timedelta

from app import ai, main
from app.config import settings
from app.db import AppSetting, SessionLocal
from app.ledger import TAIPEI


def _login(client):
    assert client.post("/api/v1/admin/login", json={"password": "test-admin-password"}).status_code == 200


def _issue_black(client, note="VIP_親友封測黑卡_01"):
    _login(client)
    r = client.post("/api/v1/admin/passes/manual", json={"plan": "vip_black", "note": note})
    assert r.status_code == 200, r.text
    return r.json()


def _mock_voice(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(ai, "lounge_chat", lambda *a, **kw: "嗯，我在這裡，慢慢說。")
    monkeypatch.setattr(ai, "synthesize_speech", lambda *a, **kw: b"\xff\xfb\x10\xc0" + b"\x00" * 120)


def test_vip_black_is_permanent_and_works_for_all_roles(client, monkeypatch):
    _mock_voice(monkeypatch)
    body = _issue_black(client)
    assert body["is_permanent"] is True
    assert body["label"] == "♾️ 永久 VIP 黑卡（全角色通用）"
    assert body["voice_daily_limit"] == 20
    assert body["expires_at"].startswith("2099-12-31")
    for role in ("bartender", "listener", "crush_sim"):
        v = client.post("/api/v1/lounge/verify-pass", json={"pass_code": body["code"], "visitor_id": f"vip-{role}"})
        assert v.status_code == 200, v.text
        assert v.json()["is_permanent"] is True
        c = client.post("/api/v1/lounge/chat", json={"role": role, "message": "嗨", "pass_code": body["code"], "visitor_id": f"vip-{role}"})
        assert c.status_code == 200, c.text
        assert c.json()["unlocked_by_pass"] is True


def test_vip_black_daily_voice_quota_and_taipei_reset(client, monkeypatch):
    _mock_voice(monkeypatch)
    code = _issue_black(client)["code"]
    today = datetime.now(TAIPEI).strftime("%Y-%m-%d")
    with SessionLocal() as db:
        db.add(AppSetting(key=f"pass_stats:{code}", value=json.dumps({"voice_date": today, "today_voice_turns": 19})))
        db.commit()
    ok = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": "想聽你的聲音", "pass_code": code, "voice_call": True})
    assert ok.status_code == 200, ok.text
    assert ok.json()["audio_url"]
    assert ok.json()["voice_quota_exhausted"] is False

    blocked = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": "再陪我一下", "pass_code": code, "voice_call": True})
    assert blocked.status_code == 200, blocked.text
    bj = blocked.json()
    assert bj["audio_url"] is None
    assert bj["voice_quota_exhausted"] is True
    assert "00:00" in bj["voice_quota_notice"]
    assert bj["reply"]

    text = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": "那我們用文字聊", "pass_code": code})
    assert text.status_code == 200 and text.json()["unlocked_by_pass"] is True

    # 前一個台北日的用量：新的一天自動歸零
    yesterday = (datetime.now(TAIPEI) - timedelta(days=1)).strftime("%Y-%m-%d")
    with SessionLocal() as db:
        row = db.get(AppSetting, f"pass_stats:{code}")
        row.value = json.dumps({"voice_date": yesterday, "today_voice_turns": 20})
        db.commit()
    listed = [i for i in client.get("/api/v1/admin/passes/manual").json()["items"] if i["code"] == code][0]
    assert listed["telemetry"]["today_voice_turns"] == 0
    again = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": "早安", "pass_code": code, "voice_call": True})
    assert again.json()["audio_url"]
    assert again.json()["voice_quota_exhausted"] is False


def test_admin_telemetry_and_memory_preview(client, monkeypatch):
    _mock_voice(monkeypatch)
    code = _issue_black(client)["code"]
    vid = "vip-telemetry-visitor"
    client.post("/api/v1/lounge/verify-pass", json={"pass_code": code, "visitor_id": vid})
    for role, msg in (("listener", "叫我阿澄就好，最近常加班到半夜失眠"), ("listener", "今天也撐到很晚"), ("bartender", "陪我喝一杯")):
        r = client.post("/api/v1/lounge/chat", json={"role": role, "message": msg, "pass_code": code, "visitor_id": vid})
        assert r.status_code == 200, r.text
    call = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": "講電話吧", "pass_code": code, "visitor_id": vid, "voice_call": True})
    assert call.status_code == 200

    item = [i for i in client.get("/api/v1/admin/passes/manual").json()["items"] if i["code"] == code][0]
    assert item["note"] == "VIP_親友封測黑卡_01"
    assert item["is_permanent"] is True
    t = item["telemetry"]
    assert t["last_active_at"]
    assert t["primary_role"] == "listener"
    assert t["role_counts"] == {"listener": 3, "bartender": 1}
    assert t["total_text_turns"] == 3
    assert t["today_voice_turns"] == 1
    assert t["voice_daily_limit"] == 20
    assert t["warmth_degree"] is not None and 52 <= t["warmth_degree"] <= 92
    m = item["memory_preview"]
    assert "preferred_nickname" in m and "habit_count" in m and "habit_summary" in m
    assert "last_chat_summary" not in m
