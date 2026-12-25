"""驗證六項終極修復的後端核心：TTS 繁轉簡＋language_code=zh、VIP 黑卡 Cookie＋WS 連續 5 回合零付費牆。"""

import json

from app import ai, elevenlabs_quota, tts_preprocess


def test_tts_preprocess_simplified_and_chunk_boundary():
    assert tts_preprocess.supports_language_code("eleven_flash_v2_5") is True
    assert tts_preprocess.supports_language_code("eleven_turbo_v2_5") is True
    assert tts_preprocess.supports_language_code("eleven_v3") is False

    out1 = tts_preprocess.prepare_for_elevenlabs("這麼晚了還不睡喔？")
    assert "这" in out1 and "么" in out1 and "还" in out1 and "睡" in out1
    assert "喔" not in out1
    assert "哦" in out1

    out2 = tts_preprocess.prepare_for_elevenlabs("早點睡啦")
    assert out2 == "早点睡啦"

    # 避免把「不｜睡」切斷造成聲調偏移
    assert tts_preprocess.should_flush_tts_chunk("這麼晚了還不", False) is False
    assert tts_preprocess.should_flush_tts_chunk("這麼晚了還不睡", False) is True
    assert tts_preprocess.should_flush_tts_chunk("早點", False) is False
    assert tts_preprocess.should_flush_tts_chunk("早點睡啦。", False) is True


def test_vip_black_cookie_persists_across_ws_5_turns_without_paywall(client, monkeypatch):
    # 1. 管理員核發永久 VIP 黑卡
    login = client.post("/api/v1/admin/login", json={"password": "test-admin-password"})
    assert login.status_code == 200
    issued = client.post("/api/v1/admin/passes/manual", json={"plan": "vip_black", "note": "boss-02"})
    assert issued.status_code == 200
    code = issued.json()["code"]

    # 2. 驗證通行碼應設定長效 glimmer_pass Cookie（兩條路徑皆支援）
    vr = client.post("/api/v1/pass/verify", json={"pass_code": code, "visitor_id": "v-boss-02"})
    assert vr.status_code == 200
    assert vr.json()["is_permanent"] is True
    set_cookie = vr.headers.get("set-cookie", "")
    assert "glimmer_pass=" in set_cookie
    assert code in set_cookie
    assert "Max-Age=31536000" in set_cookie

    # 3. /lounge/status 自動讀取 Cookie 辨識黑卡
    st = client.get("/api/v1/lounge/status")
    assert st.status_code == 200
    assert st.json()["has_active_pass"] is True
    assert st.json()["pass_code"] == code
    assert st.json()["is_permanent"] is True

    # 4. 模擬 WS 串流（驗證畫面字幕保持繁體中文），連打 5 句且 payload 故意留空 pass_code 測 Cookie 救援
    async def fake_stream(**kw):
        reply = "這麼晚了還不睡喔？早點睡啦。"
        await kw["on_text_delta"](reply)
        await kw["on_audio_chunk"]("AAAA")
        return reply, 120, 260

    monkeypatch.setattr(ai, "stream_llm_to_elevenlabs_ws", fake_stream)
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (False, "ok"))

    with client.websocket_connect("/api/v1/lounge/ws-call") as ws:
        for i in range(1, 6):
            ws.send_text(
                json.dumps(
                    {
                        "type": "turn",
                        "turn_id": f"t-{i}",
                        "role": "listener",
                        "message": f"第 {i} 句測試語音通話",
                        "history": [],
                        "pass_code": "",
                        "visitor_id": "v-boss-02",
                    }
                )
            )
            got_text = ""
            got_audio = False
            got_done = False
            while not got_done:
                msg = ws.receive_json()
                assert msg.get("type") != "error", f"第 {i} 句不應跳付費牆或錯誤：{msg}"
                if msg["type"] == "text_delta":
                    got_text += msg["delta"]
                elif msg["type"] == "audio_chunk":
                    got_audio = True
                elif msg["type"] == "turn_done":
                    got_done = True
            assert "這麼晚了還不睡喔" in got_text
            assert got_audio is True
