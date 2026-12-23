"""VIP 熟客記憶保險箱、動態問候、通行證合併與語音通話安全閥測試。"""

from app import ai
from app.config import settings
from tests.conftest import receipt


def test_memory_creation_extraction_greeting_and_pass_merge(client, monkeypatch, new_order, upload_receipt):
    monkeypatch.setattr(settings, "lounge_free_messages_per_ip_per_day", 5)
    monkeypatch.setattr(settings, "demo_mode", True)

    vid = "visitor-test-memory-001"

    # 1. 新訪客打招呼：尚未有記憶，is_returning=False
    g0 = client.post("/api/v1/lounge/greeting", json={"visitor_id": vid, "role": "listener"})
    assert g0.status_code == 200
    assert g0.json()["is_returning"] is False

    # 2. 訪客傳訊息透露名字、加班與失眠習慣 -> 自動寫入 user_memories 並回傳 memory_updated
    r1 = client.post(
        "/api/v1/lounge/chat",
        json={
            "role": "listener",
            "visitor_id": vid,
            "message": "叫我阿澄就好，最近加班到半夜都失眠睡不著，好累喔",
        },
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["memory_updated"] is True
    assert "記在心裡" in d1["memory_teaser"]
    assert d1["memory_snapshot"]["preferred_nickname"] == "阿澄"
    assert len(d1["memory_snapshot"]["habits"]) >= 1

    # 3. GET /api/v1/lounge/memory 可讀出結構化記憶
    m1 = client.get(f"/api/v1/lounge/memory?visitor_id={vid}&role=listener")
    assert m1.status_code == 200
    mj = m1.json()
    assert mj["has_memories"] is True
    assert mj["preferred_nickname"] == "阿澄"

    # 4. 熟客再次進包廂 -> 動態問候包含專屬稱呼且 is_returning=True
    g1 = client.post("/api/v1/lounge/greeting", json={"visitor_id": vid, "role": "listener"})
    assert g1.status_code == 200
    gj = g1.json()
    assert gj["is_returning"] is True
    assert "阿澄" in gj["greeting"]

    # 5. 購買並啟用 NT$599 通行證 -> visitor_id 記憶自動合併綁定到 pass_code，換裝置只帶 pass_code 也能讀出
    order_no, headers = new_order("PASS_599")
    paid = upload_receipt(order_no, headers, receipt(amount=599))
    pass_code = paid.json()["order"]["pass"]["code"]

    vp = client.post("/api/v1/lounge/verify-pass", json={"pass_code": pass_code, "visitor_id": vid})
    assert vp.status_code == 200
    assert vp.json()["valid"] is True

    m_pass = client.get(f"/api/v1/lounge/memory?pass_code={pass_code}&role=listener")
    assert m_pass.status_code == 200
    assert m_pass.json()["preferred_nickname"] == "阿澄"
    assert m_pass.json()["has_memories"] is True


def test_voice_call_free_safety_valve_caps_at_2_turns(client, monkeypatch):
    monkeypatch.setattr(settings, "lounge_free_messages_per_ip_per_day", 5)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(ai, "synthesize_speech", lambda script, voice=None, gender=None: b"\xff\xfb\x10\xc0" + b"\x00" * 120)

    # 前 2 句免費語音通話應回 200 且附 audio_url
    for i in range(1, 3):
        resp = client.post(
            "/api/v1/lounge/chat",
            json={"role": "bartender", "message": f"語音測試 {i}", "voice_call": True},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["audio_url"] is not None

    # 第 3 句免費語音通話應觸發 402 防刷爆付費牆
    blocked = client.post(
        "/api/v1/lounge/chat",
        json={"role": "bartender", "message": "語音測試 3", "voice_call": True},
    )
    assert blocked.status_code == 402
    assert blocked.json()["detail"]["paywall_required"] is True
