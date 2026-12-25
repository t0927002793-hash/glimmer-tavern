"""ElevenLabs 中文語音合成透明預處理層（前端字幕與對話紀錄一律維持繁體中文不動）。

目的：
1. 鎖定 language_code="zh"（適用 eleven_flash_v2_5 / eleven_turbo_v2_5），避免短句被誤判為日文或粵語。
2. 繁體轉簡體（opencc t2s），大幅提升 ElevenLabs 中文 G2P 四聲與咬字準確度（修正「睡」誤讀為「水」等問題）。
3. 修正簡體多音字 G2P 誤傷：
   - 簡體「么」(U+4E48) 同時對應「麼(me)」與「幺(yāo)」，ElevenLabs flash_v2_5 會在「这么晚了」誤讀為「这要晚了(zhè yāo)」；
     因此將「這麼／那麼／什麼／怎麼／多麼」詞組固定保留為無歧義的「麼」(U+9EBC)。
   - 「行」(háng vs xíng) 採詞彙級消歧：僅將無歧義 háng 詞組（如「銀行→银航」「行業→航业」「分行→分航」等）於 TTS 輸入層提示為單音字「航」，
     保留所有 xíng 詞組（「不行」「還行」「行動」「旅行」「執行」「進行」「可行」「流行」「人行道」「發行」等）原字「行」不動，嚴禁全域暴力替換。
4. 台灣日常口語與「睡、還、著、重、行」五大易錯多音字消歧正規化，並避免在串流分塊時把詞組切斷導致變調。
"""

from __future__ import annotations

import re
from functools import lru_cache

try:
    from opencc import OpenCC as _OpenCC  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover - 本機極簡測試環境降級備援
    _OpenCC = None

AUDIO_TAG_RE = re.compile(r"\[[a-zA-Z][a-zA-Z0-9_\s-]{0,24}\]")
MARKDOWN_RE = re.compile(r"[*_~\`#]+")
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
    "員": "员", "內": "内", "轉": "转", "規": "规", "動": "动", "執": "执",
    "進": "进", "發": "发", "運": "运", "舉": "举", "實": "实",
})

# 繁轉簡後的台灣口語與多音字詞彙級消歧表（僅影響 TTS 合成輸入，畫面字幕一律維持繁體不動）
_POST_T2S_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    # 「喔」在中文 TTS 容易讀成 wō 並牽連前字變調（「不睡喔」易拖成三聲水），改為輕聲「哦」四聲更穩
    ("喔", "哦"),
    # 「欸」在簡體 G2P 偶爾讀偏，改為「诶」
    ("欸", "诶"),
    # 台灣口語「幹嘛／干嘛」轉為「干吗」避免多音字誤讀
    ("干嘛", "干吗"),
    # 「睡」字相關口語正規化
    ("睡觉觉", "睡觉"),
    ("什么啊", "什麼呀"),
    # 防止簡體「么」(U+4E48，同時對應 麼 me / 幺 yāo) 被 ElevenLabs flash_v2_5 誤讀成「要 (yāo)」
    ("这么", "這麼"),
    ("那么", "那麼"),
    ("什么", "什麼"),
    ("怎么", "怎麼"),
    ("多么", "多麼"),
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
    # 「行」字詞彙級消歧（僅針對無歧義 háng 詞組，改以單音字「航」提示發音；嚴禁全域替換，所有 xíng 詞組如「不行／行動／旅行／執行／進行／可行／流行／人行道／發行／還行」均原字保留）
    ("银行", "银航"),
    ("行业", "航业"),
    ("分行", "分航"),
    ("总行", "总航"),
    ("支行", "支航"),
    ("行员", "航员"),
    ("内行", "内航"),
    ("外行", "外航"),
    ("行情", "航情"),
    ("行家", "航家"),
    ("行话", "航话"),
    ("行规", "航规"),
    ("行列", "航列"),
    ("排行榜", "排航榜"),
    ("排行", "排航"),
    ("转行", "转航"),
    ("改行", "改航"),
    ("入行", "入航"),
    ("在行", "在航"),
    ("本行", "本航"),
)

# 串流分塊時避免在詞組開頭／副詞後切斷（例如「這｜麼」「不｜睡」「早点｜睡」「还｜不睡」「银｜行」「睡｜着」「看｜着」「重｜复」「不｜行」）
_DANGLING_PREFIX_CHARS = frozenset("不還还没沒很太真最都也又再就才只剛刚早點点這这那什怎多重行著着銀银看聽听陪歸归分總总支內内外轉转改入在本排")
_PUNCT_CHARS = frozenset("，。？！、；：,.?!;:")


@lru_cache(maxsize=1)
def _get_opencc():
    if _OpenCC is None:
        return None
    try:
        return _OpenCC("t2s")
    except Exception:
        return None


def to_simplified(text: str) -> str:
    cc = _get_opencc()
    if cc is not None:
        try:
            return cc.convert(text)
        except Exception:
            pass
    return text.translate(_FALLBACK_T2S)


def supports_language_code(model_id: str) -> bool:
    """ElevenLabs Flash v2.5 與 Turbo v2.5 支援明確鎖定 language_code='zh'。"""
    m = (model_id or "").strip().lower()
    return "flash_v2_5" in m or "turbo_v2_5" in m


def prepare_for_elevenlabs(text: str, *, keep_audio_tags: bool = False) -> str:
    """將繁體中文轉為適合 ElevenLabs 標準中文咬字的預處理字串（不影響畫面繁體字幕）。"""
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
    """決定是否將 LLM 緩衝字送進 ElevenLabs WS，避免切斷「這麼」「不睡」「早點睡」「銀行」「重複」「看著」等雙字詞造成變調。"""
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
