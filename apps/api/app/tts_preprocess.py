"""ElevenLabs 中文語音合成透明預處理層（前端字幕與對話紀錄一律維持繁體中文不動）。

目的：
1. 鎖定 language_code="zh"（適用 eleven_flash_v2_5 / eleven_turbo_v2_5），避免短句被誤判為日文或粵語。
2. 繁體轉簡體（opencc t2s），大幅提升 ElevenLabs 中文 G2P 四聲與咬字準確度（修正「睡」誤讀為「水」等問題）。
3. 台灣日常口語與「睡、還、著、重、行」五大易錯多音字消歧正規化，並避免在串流分塊時把詞組切斷導致變調。
"""

from __future__ import annotations

import re
from functools import lru_cache

try:
    from opencc import OpenCC as _OpenCC  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover - 本機極簡測試環境降級備援
    _OpenCC = None

AUDIO_TAG_RE = re.compile(r"\[[a-zA-Z][a-zA-Z0-9_\s-]{0,24}\]")
MARKDOWN_RE = re.compile(r"[*_~`#]+")
ELLIPSIS_RE = re.compile(r"(?:……|\.\.\.|…)+")
MULTI_SPACE_RE = re.compile(r"\s+")

# 極簡備援繁簡對照表（僅在未安裝 opencc 時啟用；正式 Docker 環境由 requirements.txt 安裝 opencc-python-reimplemented）
_FALLBACK_T2S = str.maketrans({
    "這": "这", "麼": "么", "還": "还", "點": "点", "覺": "觉", "著": "着",
    "來": "来", "說": "说", "話": "话", "嗎": "吗", "幹": "干", "嘛": "吗",
    "喔": "哦", "欸": "诶", "沒": "没", "關": "关", "係": "系", "時": "时",
    "間": "间", "現": "现", "裡": "里", "邊": "边", "聽": "听", "見": "见",
    "過": "过", "會": "会", "對": "对", "讓": "让", "給": "给", "從": "从",
    "為": "为", "氣": "气", "體": "体", "腦": "脑", "壞": "坏", "開": "开",
    "門": "门", "問": "问", "題": "题", "難": "难", "電": "电", "機": "机",
    "訊": "讯", "該": "该", "樣": "样", "總": "总", "別": "别", "擔": "担",
    "聲": "声", "煩": "烦", "錯": "错", "謝": "谢", "歡": "欢", "愛": "爱",
    "夢": "梦", "頭": "头", "餓": "饿", "燈": "灯", "館": "馆", "廂": "厢",
    "語": "语", "號": "号", "碼": "码", "鑰": "钥", "銀": "银", "錢": "钱",
    "複": "复", "輕": "轻", "急": "急", "帳": "账", "歸": "归", "業": "业",
})

# 繁轉簡後的台灣口語與「睡、還、著、重、行」多音字消歧微調表（不影響畫面繁體字幕）
_POST_T2S_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    # 「喔」在中文 TTS 容易讀成 wō 並牽連前字變調（「不睡喔」易拖成三聲水），改為輕聲「哦」四聲更穩
    ("喔", "哦"),
    # 「欸」在簡體 G2P 偶爾讀偏，改為「诶」
    ("欸", "诶"),
    # 台灣口語「幹嘛／干嘛」轉為「干吗」避免多音字誤讀
    ("干嘛", "干吗"),
    # 「睡」字相關口語正規化
    ("睡觉觉", "睡觉"),
    ("什么啊", "什么呀"),
    # 「著」字（zhe vs zháo vs zhuó）：避免台灣異體「着/著」混用導致誤讀為 zhù
    ("睡著", "睡着"),
    ("看著", "看着"),
    ("聽著", "听着"),
    ("陪著", "陪着"),
    ("著急", "着急"),
    ("著涼", "着凉"),
    # 「重」字（zhòng vs chóng）：台灣「重覆」正規化為標準簡體「重复」，確保讀 chóng
    ("重覆", "重复"),
    ("重復", "重复"),
    # 「行」字（xíng vs háng）：確保「銀行／行業／還行」皆為標準簡體詞組
    ("銀行", "银行"),
    ("行業", "行业"),
    ("還行", "还行"),
)

# 串流分塊時避免在詞組開頭／副詞後切斷（例如「不｜睡」「早点｜睡」「还｜不睡」「银｜行」「睡｜着」「看｜着」「重｜复」「不｜行」）
_DANGLING_PREFIX_CHARS = frozenset("不還还没沒很太真最都也又再就才只剛刚早點点這这那什怎重行著着銀银看聽听陪歸归")
_PUNCT_CHARS = frozenset("，。？！、；：,.?!;:")


@lru_cache(maxsize=1)
def _get_opencc():
    if _OpenCC is None:
        return None
    try:
        return _OpenCC("t2s")
    except Exception:  # pragma: no cover
        return None


def to_simplified(text: str) -> str:
    if not text:
        return ""
    cc = _get_opencc()
    if cc is not None:
        return cc.convert(text)
    return text.translate(_FALLBACK_T2S)


def supports_language_code(model_id: str) -> bool:
    """ElevenLabs Flash v2.5 與 Turbo v2.5 支援明確鎖定 language_code='zh'。"""
    m = (model_id or "").strip().lower()
    return "flash_v2_5" in m or "turbo_v2_5" in m


def prepare_for_elevenlabs(text: str, *, keep_audio_tags: bool = False) -> str:
    """將繁體中文轉為適合 ElevenLabs 標準中文咬字的簡體預處理字串（不影響畫面繁體字幕）。"""
    if not text:
        return ""
    out = text.strip()
    if not keep_audio_tags:
        out = AUDIO_TAG_RE.sub("", out)
    out = MARKDOWN_RE.sub("", out)
    if not keep_audio_tags:
        out = ELLIPSIS_RE.sub("，", out)
    out = to_simplified(out)
    for src, dst in _POST_T2S_REPLACEMENTS:
        if src in out:
            out = out.replace(src, dst)
    out = MULTI_SPACE_RE.sub(" ", out).strip()
    return out


def should_flush_tts_chunk(buf: str, first_flushed: bool) -> bool:
    """決定是否將 LLM 緩衝字送進 ElevenLabs WS，避免切斷「不睡」「早點睡」「銀行」「重複」「看著」等雙字詞造成變調。"""
    if not buf:
        return False
    last_char = buf[-1]
    if last_char in _PUNCT_CHARS:
        return True
    if last_char in _DANGLING_PREFIX_CHARS and len(buf) < 14:
        return False
    if not first_flushed:
        return len(buf) >= 6
    return len(buf) >= 10
