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


def test_tts_hang_cross_word_boundary_not_mishit():
    """跨詞邊界不得誤把 xíng 的「行」轉成「航」（紅隊：現在行嗎、更改行程 等）。"""
    traps = {
        "現在行嗎": "现在行吗",
        "你現在行嗎？": "你现在行吗？",
        "現在行不行": "现在行不行",
        "正在行動": "正在行动",
        "還在行動": "还在行动",
        "自在行走": "自在行走",
        "實在行": "实在行",
        "更改行程": "更改行程",
        "修改行程": "修改行程",
        "更改行動": "更改行动",
        "修改行為": "修改行为",
        "安排行程": "安排行程",
        "重排行動": "重排行动",
        "編排行程": "编排行程",
        "進入行動": "进入行动",
        "深入行動": "深入行动",
        "加入行程": "加入行程",
        "部分行動": "部分行动",
        "區分行為": "区分行为",
        "劃分行為": "划分行为",
        "總行程": "总行程",
        "總行動": "总行动",
        "匯總行動": "汇总行动",
        "分支行程": "分支行程",
        "旋轉行星": "旋转行星",
        "扭轉行動": "扭转行动",
        "進行情況": "进行情况",
        "執行情況": "执行情况",
        "旅行情況": "旅行情况",
        "進行家庭": "进行家庭",
        "旅行家": "旅行家",
        "進行話題": "进行话题",
        "進行規劃": "进行规划",
        "執行規定": "执行规定",
        "例行規定": "例行规定",
        "進行列車": "进行列车",
        "進行員工": "进行员工",
        "執行員": "执行员",
        "飛行員": "飞行员",
        "國內行動": "国内行动",
        "室內行走": "室内行走",
        "額外行李": "额外行李",
        "戶外行走": "户外行走",
        "國外行人": "国外行人",
        "基本行動": "基本行动",
        "原本行程": "原本行程",
        "版本行為": "版本行为",
        "樣本行李": "样本行李",
        "金銀行李": "金银行李",
        "同行者": "同行者",
        "同行人": "同行人",
        "一起同行": "一起同行",
        "一行人": "一行人",
        "銀行重要文件": "银航重要文件",
    }
    for src, expected in traps.items():
        out = tts_preprocess.prepare_for_elevenlabs(src)
        assert out == expected, f"跨詞誤傷：{src} -> {out}，應為 {expected}"

    xing = tts_preprocess.prepare_for_elevenlabs("這趟旅行行動還行，執行進行可行，人行道流行發行，這麼晚了")
    assert xing == "这趟旅行行动还行，执行进行可行，人行道流行发行，這麼晚了", xing


def test_tts_hang_dictionary_compounds_still_disambiguated():
    """20 組 háng 詞庫在合法語境仍須提示為「航」。"""
    valid = {
        "銀行": "银航",
        "銀行重要": "银航重要",
        "銀行李先生": "银航李先生",
        "行業": "航业",
        "深入行業": "深入航业",
        "所在行業": "所在航业",
        "分行": "分航",
        "分行行員": "分航航员",
        "總行": "总航",
        "支行": "支航",
        "分支行": "分支航",
        "行員": "航员",
        "內行": "内航",
        "內行人": "内航人",
        "外行": "外航",
        "外行人": "外航人",
        "行情": "航情",
        "好轉行情": "好转航情",
        "行家": "航家",
        "行話": "航话",
        "行規": "航规",
        "行列": "航列",
        "排行榜": "排航榜",
        "排行": "排航",
        "很在行": "很在航",
        "你真在行": "你真在航",
        "在行的": "在航的",
        "想改行": "想改航",
        "打算改行": "打算改航",
        "想轉行": "想转航",
        "剛入行": "刚入航",
        "本行": "本航",
    }
    for src, expected in valid.items():
        out = tts_preprocess.prepare_for_elevenlabs(src)
        assert out == expected, f"háng 詞組漏轉：{src} -> {out}，應為 {expected}"


def test_tts_chunk_never_splits_bank_or_important_mid_word():
    """串流分塊不得把「銀｜行」「行｜重」「重｜要」從詞中間切開，即使緩衝已超過 14 字。"""
    for n in range(1, 24):
        for tail in ("銀", "行", "重"):
            buf = "啊" * (n - 1) + tail
            assert tts_preprocess.should_flush_tts_chunk(buf, True) is False, buf
            assert tts_preprocess.should_flush_tts_chunk(buf, False) is False, buf

    def chunks(text: str, step: int) -> list[str]:
        buf, first, out = "", False, []
        for i in range(0, len(text), step):
            buf += text[i : i + step]
            if tts_preprocess.should_flush_tts_chunk(buf, first):
                out.append(buf)
                buf, first = "", True
        if buf:
            out.append(buf)
        return out

    for text in (
        "晚安。我很不很不很不很不很不銀行重要文件",
        "這麼晚了還不睡喔？看著銀行重要文件一直重複真的不行，早點睡著啦！",
    ):
        for step in (1, 2, 3):
            parts = chunks(text, step)
            for a, b in zip(parts, parts[1:]):
                assert not (a.endswith(("銀", "银")) and b.startswith("行")), parts
                assert not (a.endswith("行") and b.startswith("重")), parts
                assert not (a.endswith("重") and b.startswith(("要", "複", "复"))), parts
            joined = "".join(tts_preprocess.prepare_for_elevenlabs(p) for p in parts)
            assert "银航重要" in joined, joined


def test_tts_preprocess_does_not_change_traditional_source_text():
    """預處理只產生 TTS 輸入副本，呼叫端持有的繁體原文（畫面字幕）不得被改動。"""
    src = "現在行嗎？看著銀行重要文件，更改行程也沒關係"
    snapshot = str(src)
    tts_preprocess.prepare_for_elevenlabs(src)
    assert src == snapshot
    assert "現在行嗎" in src and "銀行" in src
