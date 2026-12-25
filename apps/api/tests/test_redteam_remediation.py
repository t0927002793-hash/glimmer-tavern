"""紅隊退修回歸測試：
1. 402 攔截前不得誤扣文字額度（HTTP /api/v1/lounge/chat 與 WS /api/v1/lounge/ws-call）。
2. 封堵偽造 X-Forwarded-For 重置免費 2 句語音上限，並排除 Cloudflare 代理段避免不同新客誤共用額度池。
3. TTS 預處理覆蓋「睡、還、著、重、行」五字詞彙級消歧、防止「這麼→這要」多音字誤傷與串流邊界防切斷。
"""

import json

from app import ai, elevenlabs_quota, security, tts_preprocess
from app.config import settings


def test_http_voice_call_402_does_not_deduct_text_quota(client, monkeypatch):
    monkeypatch.setattr(ai, "lounge_chat", lambda *a, **kw: "晚安，慢慢說。")
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (True, "test"))

    for i in range(1, 3):
        r = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": f"語音{i}", "voice_call": True})
        assert r.status_code == 200, r.text
        assert r.json()["message_index"] == i

    st2 = client.get("/api/v1/lounge/status").json()
    assert st2["used_count"] == 2
    assert st2["remaining_free"] == 3

    for i in range(3, 5):
        r = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": f"語音{i}", "voice_call": True})
        assert r.status_code == 402, r.text
        st = client.get("/api/v1/lounge/status").json()
        assert st["used_count"] == 2, f"第 {i} 句 402 後文字額度被誤扣為 {st['used_count']}"
        assert st["remaining_free"] == 3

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

    st0 = client.get(
        "/api/v1/lounge/status",
        headers={"CF-Connecting-IP": "61.220.10.77", "X-Forwarded-For": "1.2.3.4, 61.220.10.77, 162.158.10.5"},
    )
    assert st0.status_code == 200
    assert "glimmer_anon_id=" in st0.headers.get("set-cookie", "")

    for i, fake_xff in enumerate(["1.1.1.1, 61.220.10.77, 162.158.10.5", "2.2.2.2, 61.220.10.77, 162.158.10.5"], start=1):
        with client.websocket_connect(
            "/api/v1/lounge/ws-call",
            headers={"CF-Connecting-IP": "61.220.10.77", "X-Forwarded-For": fake_xff},
        ) as ws:
            ws.send_text(json.dumps({"type": "turn", "turn_id": f"spoof-{i}", "role": "listener", "message": f"第{i}句", "history": []}))
            while True:
                msg = ws.receive_json()
                assert msg["type"] != "error", msg
                if msg["type"] == "turn_done":
                    break

    for fake_headers in [
        {"CF-Connecting-IP": "61.220.10.77", "X-Forwarded-For": "9.9.9.9, 61.220.10.77, 162.158.10.5"},
        {"X-Forwarded-For": "8.8.8.8, 61.220.10.77, 162.158.10.5, 10.0.0.1"},
        {"CF-Connecting-IP": "61.220.10.99", "X-Forwarded-For": "7.7.7.7"},
    ]:
        with client.websocket_connect("/api/v1/lounge/ws-call", headers=fake_headers) as ws:
            ws.send_text(json.dumps({"type": "turn", "turn_id": "spoof-blk", "role": "listener", "message": "想繞過", "history": []}))
            err = ws.receive_json()
            assert err["type"] == "error" and err["status"] == 402, f"應被 402 擋下，實際：{err}"


def test_cloudflare_proxy_cidr_excluded_and_distinct_visitors_isolated(client, monkeypatch):
    monkeypatch.setattr(settings, "render_external_url", "https://glimmer-tavern.onrender.com")
    monkeypatch.setattr(ai, "lounge_chat", lambda *a, **kw: "晚安。")
    monkeypatch.setattr(elevenlabs_quota, "should_throttle_lounge_tts", lambda **kw: (True, "test"))

    # 1. XFF 含攻擊者偽造(左) + 真實用戶(中) + Cloudflare 代理 IP(右)：必須精準取 61.220.10.42
    ip, src = security.extract_client_ip_with_meta(
        {"x-forwarded-for": "45.33.32.99, 61.220.10.42, 162.158.10.5"},
        "10.0.0.2",
    )
    assert ip == "61.220.10.42" and src == "xff-rightmost-non-cf"

    # 2. IPv6 Cloudflare 代理段同樣排除
    ip6, src6 = security.extract_client_ip_with_meta(
        {"x-forwarded-for": "45.33.32.1, 61.220.10.55, 2606:4700::1234"},
        "10.0.0.2",
    )
    assert ip6 == "61.220.10.55" and src6 == "xff-rightmost-non-cf"

    # 3. 兩位不同真實路人經過同一個 Cloudflare 邊緣 IP (162.158.10.5) 絕不可共用額度池
    for i in range(1, 3):
        r = client.post(
            "/api/v1/lounge/chat",
            json={"role": "listener", "message": f"A-{i}", "voice_call": True},
            headers={"X-Forwarded-For": "45.33.32.99, 61.220.10.42, 162.158.10.5"},
        )
        assert r.status_code == 200, r.text
    r_a3 = client.post(
        "/api/v1/lounge/chat",
        json={"role": "listener", "message": "A-3", "voice_call": True},
        headers={"X-Forwarded-For": "45.33.32.88, 61.220.10.42, 162.158.10.5"},
    )
    assert r_a3.status_code == 402

    client.cookies.clear()
    r_b1 = client.post(
        "/api/v1/lounge/chat",
        json={"role": "listener", "message": "B-1", "voice_call": True},
        headers={"X-Forwarded-For": "61.220.10.88, 162.158.10.5"},
    )
    assert r_b1.status_code == 200, f"不同路人經同 Cloudflare IP 不應被誤擋：{r_b1.text}"


def test_tts_preprocess_five_target_characters_and_me_disambiguation():
    sample = "這麼晚了還不睡喔？看著銀行重要文件一直重複真的不行，早點睡著啦！"
    out = tts_preprocess.prepare_for_elevenlabs(sample)

    # 1. 防止「这么」簡體「么」(yāo/me) 被讀成「這要晚了」
    assert "這麼晚了" in out, f"這麼晚了應保留『這麼』防誤讀這要：{out}"
    assert "这么" not in out

    # 2. 「行」詞彙級分流：銀行 -> 银航 (háng)，不行 -> 不行 (xíng) 不可誤傷
    assert "银航" in out, f"銀行應於 TTS 層消歧為银航：{out}"
    assert "银行" not in out
    assert "不行" in out, f"不行應保留行(xíng)：{out}"

    # 3. 其餘目標字（睡、還、著、重）皆精準到位
    for token in ("还不睡哦", "看着", "重要", "重复", "早点睡着啦"):
        assert token in out, f"missing {token} in {out}"

    # 4. 其他「麼」詞組與 háng / xíng 詞彙分流驗證（嚴禁全域替換「行」）
    assert tts_preprocess.prepare_for_elevenlabs("那麼晚了怎麼什麼都不說多麼可惜") == "那麼晚了怎麼什麼都不说多麼可惜"
    hang_out = tts_preprocess.prepare_for_elevenlabs("這間分行行員在金融行業很內行，外行看不懂排行榜")
    for token in ("分航", "航员", "航业", "内航", "外航", "排航榜"):
        assert token in hang_out, f"missing {token} in {hang_out}"

    xing_out = tts_preprocess.prepare_for_elevenlabs("這趟旅行行動還行，執行進行可行，人行道流行發行")
    for token in ("旅行", "行动", "还行", "执行", "进行", "可行", "人行道", "流行", "发行"):
        assert token in xing_out, f"xíng 詞組不可被誤傷：{token} in {xing_out}"
    assert "航" not in xing_out

    # 5. 串流分塊邊界不得在雙字詞開頭切斷
    assert tts_preprocess.should_flush_tts_chunk("去銀", False) is False
    assert tts_preprocess.should_flush_tts_chunk("不要重", False) is False
    assert tts_preprocess.should_flush_tts_chunk("先看", False) is False
    assert tts_preprocess.should_flush_tts_chunk("我這", False) is False
