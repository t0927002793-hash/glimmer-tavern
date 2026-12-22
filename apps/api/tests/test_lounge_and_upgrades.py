
"""微醺包廂、懸念初探、星座加值與 AI 文字客服端點測試。"""

from app import ai
from app.config import settings
from tests.conftest import png, receipt


def test_lounge_free_5_messages_3rd_voice_6th_paywall_and_pass_unlock(client, monkeypatch, new_order, upload_receipt):
    monkeypatch.setattr(settings, "lounge_free_messages_per_ip_per_day", 5)
    seen_roles = []
    seen_voices = []

    def fake_lounge_chat(role, message, history, target_sample=""):
        seen_roles.append((role, target_sample))
        return f"【{role}回覆】收到：{message}"

    def fake_tts(script, voice=None):
        seen_voices.append(voice)
        return b"\xff\xfb\x10\xc0" + b"\x00" * 200

    monkeypatch.setattr(ai, "lounge_chat", fake_lounge_chat)
    monkeypatch.setattr(ai, "synthesize_speech", fake_tts)

    # 初始狀態：剩餘 5 句免費
    st = client.get("/api/v1/lounge/status")
    assert st.status_code == 200
    assert st.json()["free_limit"] == 5
    assert st.json()["remaining_free"] == 5
    assert len(st.json()["roles"]) == 3

    # 前 5 句免費試聊，第 3 句附贈 edge-tts 短語音
    audio_url = None
    for idx in range(1, 6):
        role = "bartender" if idx != 3 else "listener"
        resp = client.post(
            "/api/v1/lounge/chat",
            json={"role": role, "message": f"第 {idx} 句測試"},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["message_index"] == idx
        assert data["remaining_free"] == 5 - idx
        assert data["unlocked_by_pass"] is False
        if idx == 3:
            assert data["audio_url"] is not None
            audio_url = data["audio_url"]
        else:
            assert data["audio_url"] is None

    assert seen_voices == ["zh-TW-HsiaoChenNeural"]

    # 第 3 句簽章語音可正常存取，竄改簽章應 403
    audio_resp = client.get(audio_url)
    assert audio_resp.status_code == 200
    assert audio_resp.headers["content-type"].startswith("audio/mpeg")
    bad_audio = client.get(audio_url + "tamper")
    assert bad_audio.status_code == 403

    # 第 6 句免費額度用盡 -> 回 402 + paywall_required: true
    blocked = client.post(
        "/api/v1/lounge/chat",
        json={"role": "bartender", "message": "第 6 句應該被擋下"},
    )
    assert blocked.status_code == 402
    detail = blocked.json()["detail"]
    assert detail["paywall_required"] is True

    # 購買 NT$599 七日通行證並驗證 -> 第 6 句起可無限暢聊（且支援 crush_sim 帶 target_sample）
    order_no, headers = new_order("PASS_599")
    paid = upload_receipt(order_no, headers, receipt(amount=599))
    pass_code = paid.json()["order"]["pass"]["code"]

    verify = client.post("/api/v1/lounge/verify-pass", json={"pass_code": pass_code})
    assert verify.status_code == 200
    assert verify.json()["valid"] is True

    unlocked = client.post(
        "/api/v1/lounge/chat",
        json={
            "role": "crush_sim",
            "message": "這週五有空嗎？",
            "target_sample": "最近有點忙欸，晚點再回你喔",
            "pass_code": pass_code,
        },
    )
    assert unlocked.status_code == 200, unlocked.text
    u_data = unlocked.json()
    assert u_data["unlocked_by_pass"] is True
    assert u_data["remaining_free"] is None
    assert seen_roles[-1] == ("crush_sim", "最近有點忙欸，晚點再回你喔")


def test_preview_suspense_hook_and_zodiac_bonus_not_leaked_before_payment(client, monkeypatch, upload_receipt):
    captured = {}

    def fake_analyze(images, relationship, question, history, user_zodiac="", partner_zodiac=""):
        captured["user_zodiac"] = user_zodiac
        captured["partner_zodiac"] = partner_zodiac
        return ai.DEMO_ANALYSIS.model_copy(
            update={
                "hidden_clue_count": 4,
                "teaser_hook": "偵測到對方在回覆間隔與語氣轉折中藏著未說破的顧慮。",
                "compatibility_insight": "天蠍與水瓶屬於高張力互補組合，建議晚間 21:30 後以輕鬆生活話題破冰。",
            }
        )

    monkeypatch.setattr(ai, "analyze_chat", fake_analyze)

    resp = client.post(
        "/api/v1/analyze",
        files=[("images", ("chat.png", png(), "image/png"))],
        data={
            "relationship": "曖昧中",
            "question": "他是在冷淡嗎？",
            "user_zodiac": "天蠍座",
            "partner_zodiac": "水瓶座",
        },
    )
    assert resp.status_code == 200, resp.text
    assert captured == {"user_zodiac": "天蠍座", "partner_zodiac": "水瓶座"}

    body = resp.json()
    order = body["order"]
    headers = {"X-Access-Token": body["access_token"]}

    # 未付款前：初探只含懸念鉤子與加值旗標，絕不外洩完整報告或 compatibility_insight 內文
    assert order["status"] == "PENDING"
    assert order["preview"]["relationship_temperature"] == 62
    assert order["preview"]["hidden_clue_count"] == 4
    assert "未說破的顧慮" in order["preview"]["teaser_hook"]
    assert order["preview"]["has_compatibility_bonus"] is True
    assert "report" not in order
    assert "高張力互補組合" not in resp.text

    # 付款後：完整報告包含 compatibility_insight
    co = client.post(
        f"/api/v1/orders/{order['order_no']}/checkout",
        json={"plan_code": "SINGLE_199", "agree_terms": True},
        headers=headers,
    )
    assert co.status_code == 200
    paid = upload_receipt(order["order_no"], headers, receipt(amount=199))
    assert paid.status_code == 200
    paid_order = paid.json()["order"]
    assert paid_order["status"] == "PAID"
    assert "天蠍與水瓶" in paid_order["report"]["compatibility_insight"]


def test_support_chat_endpoint_and_daily_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "support_chat_per_ip_per_day", 2)
    monkeypatch.setattr(ai, "support_chat", lambda msg, hist: f"客服回覆：{msg}")

    r1 = client.post("/api/v1/support/chat", json={"message": "請問怎麼付款？"})
    assert r1.status_code == 200
    assert r1.json()["remaining_today"] == 1
    assert r1.json()["daily_limit"] == 2

    r2 = client.post("/api/v1/support/chat", json={"message": "截圖會保存嗎？"})
    assert r2.status_code == 200
    assert r2.json()["remaining_today"] == 0

    r3 = client.post("/api/v1/support/chat", json={"message": "超過上限"})
    assert r3.status_code == 429
