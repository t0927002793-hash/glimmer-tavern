"""紅隊退修回歸測試：
1. 402 攔截前不得誤扣文字額度（HTTP /api/v1/lounge/chat 與 WS /api/v1/lounge/ws-call）。
2. 封堵偽造 X-Forwarded-For 重置免費 2 句語音上限，並強制簽章 HttpOnly 裝置 Cookie (glimmer_anon_id)。
3. TTS 預處理覆蓋「睡、還、著、重、行」五字與串流邊界防切斷。
"""

import json

from app import ai, elevenlabs_quota, tts_preprocess
from app.config import settings


def test_http_voice_call_402_does_not_deduct_text_quota(client, monkeypatch):
    monkeypatch.setattr(ai, "lounge_chat", lambda *a, **kw: "晚安，慢慢說。")
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (True, "test"))

    # 前 2 句語音通話應成功，文字額度為 2 / 5
    for i in range(1, 3):
        r = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": f"語音{i}", "voice_call": True})
        assert r.status_code == 200, r.text
        assert r.json()["message_index"] == i

    st2 = client.get("/api/v1/lounge/status").json()
    assert st2["used_count"] == 2
    assert st2["remaining_free"] == 3

    # 第 3、4 句語音被 402 攔截，嚴禁誤扣文字額度（必須維持 2 / 5，remaining_free 維持 3）
    for i in range(3, 5):
        r = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": f"語音{i}", "voice_call": True})
        assert r.status_code == 402, r.text
        st = client.get("/api/v1/lounge/status").json()
        assert st["used_count"] == 2, f"第 {i} 句 402 後文字額度被誤扣為 {st['used_count']}"
        assert st["remaining_free"] == 3

    # 剩下 3 句純文字試聊應全部成功（2 -> 3 -> 4 -> 5），第 6 句才 402
    for expected in (3, 4, 5):
        r = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": f"純文字{expected}", "voice_call": False})
        assert r.status_code == 200, r.text
        assert r.json()["message_index"] == expected

    r6 = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": "超額文字", "voice_call": False})
    assert r6.status_code == 402
    assert client.get("/api/v1/lounge/status").json()["used_count"] == 5


def test_ws_voice_call_402_does_not_deduct_text_quota(client, monkeypatch):
    async def fake_stream(**kw):
        await kw["on_text_delta"]("早點睡啦。")
        await kw["on_audio_chunk"]("AAAA")
        return "早點睡啦。", 50, 120

    monkeypatch.setattr(ai, "stream_llm_to_elevenlabs_ws", fake_stream)
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (False, "ok"))

    with client.websocket_connect("/api/v1/lounge/ws-call") as ws:
        for i in range(1, 3):
            ws.send_text(json.dumps({"type": "turn", "turn_id": f"ok-{i}", "role": "listener", "message": f"嗨{i}", "history": []}))
            while True:
                msg = ws.receive_json()
                assert msg["type"] != "error", msg
                if msg["type"] == "turn_done":
                    break

        # 第 3、4 句 WS 語音被 402 攔截，不得扣文字額度
        for i in range(3, 5):
            ws.send_text(json.dumps({"type": "turn", "turn_id": f"blk-{i}", "role": "listener", "message": f"被擋{i}", "history": []}))
            err = ws.receive_json()
            assert err["type"] == "error" and err["status"] == 402

    st = client.get("/api/v1/lounge/status").json()
    assert st["used_count"] == 2
    assert st["remaining_free"] == 3


def test_ws_and_http_xff_spoofing_cannot_bypass_free_limit(client, monkeypatch):
    async def fake_stream(**kw):
        await kw["on_text_delta"]("收到。")
        await kw["on_audio_chunk"]("AAAA")
        return "收到。", 50, 100

    monkeypatch.setattr(ai, "stream_llm_to_elevenlabs_ws", fake_stream)
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (False, "ok"))
    monkeypatch.setattr(settings, "render_external_url", "https://glimmer-tavern.onrender.com")

    # 1. 先呼叫 /lounge/status 取得 HttpOnly 簽章裝置 Cookie (glimmer_anon_id)
    st0 = client.get(
        "/api/v1/lounge/status",
        headers={"CF-Connecting-IP": "198.51.100.77", "X-Forwarded-For": "1.2.3.4, 198.51.100.77"},
    )
    assert st0.status_code == 200
    assert "glimmer_anon_id=" in st0.headers.get("set-cookie", "")

    # 2. 用真實邊緣 IP (CF-Connecting-IP=198.51.100.77) 但偽造不同 X-Forwarded-For 連打 2 句 WS 語音
    for i, fake_xff in enumerate(["1.1.1.1, 198.51.100.77", "2.2.2.2, 198.51.100.77"], start=1):
        with client.websocket_connect(
            "/api/v1/lounge/ws-call",
            headers={"CF-Connecting-IP": "198.51.100.77", "X-Forwarded-For": fake_xff},
        ) as ws:
            ws.send_text(json.dumps({"type": "turn", "turn_id": f"spoof-{i}", "role": "listener", "message": f"第{i}句", "history": []}))
            while True:
                msg = ws.receive_json()
                assert msg["type"] != "error", msg
                if msg["type"] == "turn_done":
                    break

    # 3. 第 3 句再偽造新 X-Forwarded-For（甚至連沒有 CF-Connecting-IP，但最右側是真實 IP 或同裝置 Cookie），都必須回 402
    for fake_headers in [
        {"CF-Connecting-IP": "198.51.100.77", "X-Forwarded-For": "9.9.9.9, 198.51.100.77"},
        {"X-Forwarded-For": "8.8.8.8, 198.51.100.77, 10.0.0.1"},
        {"CF-Connecting-IP": "203.0.113.99", "X-Forwarded-For": "7.7.7.7"},  # 換 IP 但帶同一個 glimmer_anon_id Cookie 仍被擋！
    ]:
        with client.websocket_connect("/api/v1/lounge/ws-call", headers=fake_headers) as ws:
            ws.send_text(json.dumps({"type": "turn", "turn_id": "spoof-blk", "role": "listener", "message": "想繞過", "history": []}))
            err = ws.receive_json()
            assert err["type"] == "error" and err["status"] == 402, f"應被 402 擋下，實際：{err}"


def test_tts_preprocess_five_target_characters():
    sample = "這麼晚了還不睡喔？看著銀行重要文件一直重覆真的不行，早點睡著啦。"
    out = tts_preprocess.prepare_for_elevenlabs(sample)
    for token in ("还不睡哦", "看着", "银行", "重要", "重复", "不行", "睡着"):
        assert token in out, f"missing {token} in {out}"
    # 串流分塊邊界不得在雙字詞開頭切斷
    assert tts_preprocess.should_flush_tts_chunk("去銀", False) is False
    assert tts_preprocess.should_flush_tts_chunk("不要重", False) is False
    assert tts_preprocess.should_flush_tts_chunk("先看", False) is False
