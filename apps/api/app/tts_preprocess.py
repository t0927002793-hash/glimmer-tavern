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
)

# 「行」字詞彙級消歧（僅針對 háng 詞組，改以單音字「航」提示發音；嚴禁全域替換）。
# 每條規則都帶前後詞界保護（固定寬度 lookbehind / lookahead），避免跨詞誤傷，例如：
#   「现在行吗」(現＋在行) 、「更改行程」(更＋改行) 、「安排行程」(安＋排行) 、「部分行动」(部＋分行)、
#   「进入行动」(进＋入行) 、「进行情况」(进＋行情) 、「旅行家」(旅＋行家) 、「飞行员」(飞＋行员) 等。
# 「在行」只在有明確 háng 語境（前面是程度詞，或後面是語氣詞／標點／句尾）時才替換。
_HANG_REGEX_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<![金收])银行"), "银航"),
    (re.compile(r"(?<![进执实推旅流可例举履施运行游试])行业"), "航业"),
    (re.compile(r"(?<![部区分划充十])分行(?![动程为走驶李])"), "分航"),
    (re.compile(r"(?<![汇归])总行(?![动程为走驶李])"), "总航"),
    (re.compile(r"支行(?![动程为走驶李])"), "支航"),
    (re.compile(r"(?<![进执飞随旅送陪同])行员"), "航员"),
    (re.compile(r"(?<![国室海境])内行(?![动程为走驶李])"), "内航"),
    (re.compile(r"(?<![国户额海野另除室])外行(?![动程为走驶李])"), "外航"),
    (re.compile(r"(?<![进执旅流例可实推举履施运])行情"), "航情"),
    (re.compile(r"(?<![进旅执自])行家(?![庭务])"), "航家"),
    (re.compile(r"(?<![进流执旅])行话(?![题])"), "航话"),
    (re.compile(r"(?<![进执例可旅])行规(?![划定范])"), "航规"),
    (re.compile(r"(?<![进执旅])行列(?![车])"), "航列"),
    (re.compile(r"(?<![安重编])排行榜"), "排航榜"),
    (re.compile(r"(?<![安重编排])排行(?![动程为走驶李榜])"), "排航"),
    (re.compile(r"(?<!旋)转行(?![动程为走驶李星])"), "转航"),
    (re.compile(r"(?<![更修])改行(?![动程为走驶李])"), "改航"),
    (re.compile(r"(?<![进深加投混])入行(?![动程为走驶李])"), "入航"),
    (
        re.compile(
            r"(?<![现正还所自实存])"
            r"(?:(?<=[很挺蛮超太真够不最算])在行(?![动程为走驶李吗])|在行(?:(?=[的了哦喔噢哟耶啦呢吧啊呀，。！？、；：,.?!;:])|$))"
        ),
        "在航",
    ),
    (re.compile(r"(?<![基原版样课成])本行(?![动程为走驶李])"), "本航"),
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
    for pattern, dst in _HANG_REGEX_REPLACEMENTS:
        out = pattern.sub(dst, out)
    out = MULTI_SPACE_RE.sub(" ", out).strip()
    return out


def should_flush_tts_chunk(buf: str, first_flushed: bool) -> bool:
    """決定是否將 LLM 緩衝字送進 ElevenLabs WS，避免切斷「這麼」「不睡」「早點睡」「銀行」「重複」「看著」等雙字詞造成變調。"""
    if not buf:
        return False
    last_char = buf[-1]
    if last_char in _PUNCT_CHARS:
        return True
    # 緩衝結尾是詞組開頭字（如「銀」「行」「重」）時一律不切，不論緩衝多長，避免「銀｜行」「重｜要」被拆開
    if last_char in _DANGLING_PREFIX_CHARS:
        return False
    if not first_flushed:
        return len(buf) >= 6
    return len(buf) >= 10
