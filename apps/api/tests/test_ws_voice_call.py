"""測試全雙工 WebSocket 語音通話、墊詞快取、串流降級與自然台灣女生朋友 Prompt。"""

from app import ai, elevenlabs_quota
from app.config import settings


def test_female_prompts_are_natural_and_non_preachy():
    for role in ("listener", "crush_sim"):
        prompt = ai.LOUNGE_ROLES[role]["prompt"]
        assert "頂級商務會所紅牌" not in prompt
        assert "撒嬌反問" not in prompt
        assert "台灣女生" in prompt
        assert "零說教" in prompt
    assert "10 到 22 個中文字" in ai.VOICE_CALL_MODE_ADDON


def test_lounge_chat_voice_call_returns_stream_url_immediately(client, monkeypatch):
    monkeypatch.setattr(ai, "lounge_chat", lambda *a, **kw: "剛下班喔？今天是不是累炸了？")
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (False, "ok"))

    resp = client.post(
        "/api/v1/lounge/chat",
        json={"role": "listener", "message": "剛下班超累", "voice_call": True},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["audio_url"] and data["audio_url"].startswith("/api/v1/lounge/tts-stream?token=")

    # Streaming endpoint consumes token and streams audio/mpeg
    async def fake_stream(script, voice_id, model_id=None):
        yield b"\xff\xfb\x10\xc0" + b"\x00" * 64

    monkeypatch.setattr(ai, "elevenlabs_tts_stream_http", fake_stream)
    sresp = client.get(data["audio_url"])
    assert sresp.status_code == 200
    assert sresp.headers["content-type"].startswith("audio/mpeg")
    assert len(sresp.content) > 0


def test_lounge_filler_clip_synthesizes_and_caches(client, monkeypatch, tmp_path):
    calls = []

    def fake_synth(script, **kw):
        calls.append((script, kw.get("model_id")))
        return b"\xff\xfb\x10\xc0" + b"\x00" * 100

    monkeypatch.setattr(ai, "synthesize_speech", fake_synth)
    r1 = client.get("/api/v1/lounge/filler/listener/0")
    assert r1.status_code == 200
    assert r1.headers["content-type"].startswith("audio/mpeg")
    r2 = client.get("/api/v1/lounge/filler/listener/0")
    assert r2.status_code == 200
    # Second call hits disk cache (or already cached)
    assert len(calls) <= 1


def test_ws_call_full_duplex_stream_and_cancel(client, monkeypatch):
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (False, "ok"))

    async def fake_ws_stream(**kw):
        await kw["on_text_delta"]("真的假的啦，")
        await kw["on_audio_chunk"]("AAAA")
        await kw["on_text_delta"]("你現在還好嗎？")
        await kw["on_audio_chunk"]("BBBB")
        return "真的假的啦，你現在還好嗎？", 120, 310

    monkeypatch.setattr(ai, "stream_llm_to_elevenlabs_ws", fake_ws_stream)

    with client.websocket_connect("/api/v1/lounge/ws-call") as ws:
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"

        ws.send_json({
            "type": "turn",
            "turn_id": "t1",
            "role": "listener",
            "message": "今天上班超累",
            "history": [],
            "visitor_id": "ws-test-user",
        })
        events = []
        for _ in range(10):
            ev = ws.receive_json()
            events.append(ev)
            if ev["type"] == "turn_done":
                break
        types = [e["type"] for e in events]
        assert "text_delta" in types
        assert "audio_chunk" in types
        done_ev = [e for e in events if e["type"] == "turn_done"][0]
        assert done_ev["reply"] == "真的假的啦，你現在還好嗎？"
        assert done_ev["ttfa_ms"] == 310

        ws.send_json({"type": "cancel"})
        assert ws.receive_json()["type"] == "cancelled"
