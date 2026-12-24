"""ElevenLabs 點數自動監控與微醺包廂智慧節流守門員。"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .config import DATA_DIR, settings

log = logging.getLogger("glimmer.elevenlabs_quota")

TAIPEI = ZoneInfo("Asia/Taipei")
QUOTA_CACHE_TTL_SECONDS = 300.0
ALERT_YELLOW_THRESHOLD = 8000
ALERT_RED_THRESHOLD = 3000
LOUNGE_THROTTLE_REMAINING_THRESHOLD = 15000
LOUNGE_THROTTLE_DAILY_LIMIT = 50
ESTIMATED_CHARS_PER_PAID_ORDER = 250

LOUNGE_PRESETS: dict[str, tuple[str, str]] = {
    "bartender": (
        "/audio/lounge-presets/bartender_1.mp3",
        "/audio/lounge-presets/bartender_2.mp3",
    ),
    "listener": (
        "/audio/lounge-presets/listener_1.mp3",
        "/audio/lounge-presets/listener_2.mp3",
    ),
    "crush_sim": (
        "/audio/lounge-presets/crush_sim_1.mp3",
        "/audio/lounge-presets/crush_sim_2.mp3",
    ),
}

_lock = threading.Lock()
_quota_cache: tuple[float, dict[str, Any]] | None = None
_daily_lounge_counts: dict[str, int] = {}
_seen_lounge_visitors: dict[str, set[str]] = {}


def today_taipei() -> str:
    return datetime.now(TAIPEI).strftime("%Y-%m-%d")


def reset_state() -> None:
    """清除快取與當日計數（供單元測試隔離使用）。"""
    global _quota_cache
    with _lock:
        _quota_cache = None
        _daily_lounge_counts.clear()
        _seen_lounge_visitors.clear()


def get_daily_free_lounge_tts_count(date_str: str | None = None) -> int:
    day = date_str or today_taipei()
    with _lock:
        return _daily_lounge_counts.get(day, 0)


def set_daily_free_lounge_tts_count(count: int, date_str: str | None = None) -> None:
    day = date_str or today_taipei()
    with _lock:
        _daily_lounge_counts[day] = max(0, int(count))


def increment_daily_free_lounge_tts_count(date_str: str | None = None) -> int:
    day = date_str or today_taipei()
    with _lock:
        new_val = _daily_lounge_counts.get(day, 0) + 1
        _daily_lounge_counts[day] = new_val
        # 只保留近幾天的鍵避免記憶體無限制增長
        if len(_daily_lounge_counts) > 7:
            for old_key in sorted(_daily_lounge_counts.keys())[:-7]:
                _daily_lounge_counts.pop(old_key, None)
        return new_val


def is_first_lounge_voice_trigger(visitor_key: str, date_str: str | None = None) -> bool:
    day = date_str or today_taipei()
    with _lock:
        return visitor_key not in _seen_lounge_visitors.get(day, set())


def mark_lounge_voice_triggered(visitor_key: str, date_str: str | None = None) -> None:
    day = date_str or today_taipei()
    with _lock:
        bucket = _seen_lounge_visitors.setdefault(day, set())
        bucket.add(visitor_key)
        if len(_seen_lounge_visitors) > 7:
            for old_key in sorted(_seen_lounge_visitors.keys())[:-7]:
                _seen_lounge_visitors.pop(old_key, None)


def compute_alert_level(remaining_characters: int) -> str:
    if remaining_characters < ALERT_RED_THRESHOLD:
        return "red"
    if remaining_characters < ALERT_YELLOW_THRESHOLD:
        return "yellow"
    return "green"


def _alert_message(level: str) -> str:
    if level == "red":
        return "剩餘點數低於 3,000 點，建議立即升級 $11 Creator 方案以免付費語音中斷"
    if level == "yellow":
        return "剩餘點數低於 8,000 點，請留意用量（包廂免費語音已自動節流）"
    if level == "green":
        return "點數充裕，全站語音服務正常運行"
    return "尚未取得 ElevenLabs 用量資訊"


def _fetch_subscription_raw(api_key: str) -> dict[str, Any]:
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/user/subscription",
        headers={"xi-api-key": api_key, "Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=8.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_elevenlabs_quota(force_refresh: bool = False) -> dict[str, Any]:
    """查詢 ElevenLabs 訂閱點數用量（60 秒記憶體 TTL 快取，失敗時安全降級不拋 500）。"""
    global _quota_cache
    daily_count = get_daily_free_lounge_tts_count()
    api_key = settings.elevenlabs_api_key.strip()

    if not api_key:
        return {
            "available": False,
            "error": "尚未設定 ELEVENLABS_API_KEY",
            "tier": None,
            "character_count": None,
            "character_limit": None,
            "remaining_characters": None,
            "usage_percent": None,
            "estimated_paid_orders": None,
            "next_reset_unix": None,
            "next_reset_iso": None,
            "alert_level": "unknown",
            "alert_message": "尚未設定 ElevenLabs 金鑰",
            "daily_free_lounge_tts_count": daily_count,
            "daily_free_lounge_tts_limit": LOUNGE_THROTTLE_DAILY_LIMIT,
            "lounge_throttle_remaining_threshold": LOUNGE_THROTTLE_REMAINING_THRESHOLD,
            "lounge_throttle_active": daily_count >= LOUNGE_THROTTLE_DAILY_LIMIT,
        }

    now = time.monotonic()
    raw: dict[str, Any] | None = None
    with _lock:
        if not force_refresh and _quota_cache is not None and (now - _quota_cache[0]) < QUOTA_CACHE_TTL_SECONDS:
            raw = _quota_cache[1]

    if raw is None:
        try:
            raw = _fetch_subscription_raw(api_key)
            with _lock:
                _quota_cache = (time.monotonic(), raw)
        except Exception as exc:
            log.warning("ElevenLabs 用量查詢失敗，安全降級：%s", type(exc).__name__)
            return {
                "available": False,
                "error": f"查詢暫時失敗（{type(exc).__name__}）",
                "tier": None,
                "character_count": None,
                "character_limit": None,
                "remaining_characters": None,
                "usage_percent": None,
                "estimated_paid_orders": None,
                "next_reset_unix": None,
                "next_reset_iso": None,
                "alert_level": "unknown",
                "alert_message": "ElevenLabs 用量 API 暫時無法連線，稍後將自動重試",
                "daily_free_lounge_tts_count": daily_count,
                "daily_free_lounge_tts_limit": LOUNGE_THROTTLE_DAILY_LIMIT,
                "lounge_throttle_remaining_threshold": LOUNGE_THROTTLE_REMAINING_THRESHOLD,
                "lounge_throttle_active": daily_count >= LOUNGE_THROTTLE_DAILY_LIMIT,
            }

    character_count = int(raw.get("character_count") or 0)
    character_limit = int(raw.get("character_limit") or 0)
    remaining_characters = max(0, character_limit - character_count)
    usage_percent = round((character_count / character_limit) * 100.0, 1) if character_limit > 0 else 0.0
    estimated_paid_orders = remaining_characters // ESTIMATED_CHARS_PER_PAID_ORDER
    next_reset_unix = raw.get("next_character_count_reset_unix")
    next_reset_iso = (
        datetime.fromtimestamp(int(next_reset_unix), tz=timezone.utc).astimezone(TAIPEI).isoformat()
        if next_reset_unix
        else None
    )
    alert_level = compute_alert_level(remaining_characters)
    lounge_throttle_active = (
        remaining_characters <= LOUNGE_THROTTLE_REMAINING_THRESHOLD
        or daily_count >= LOUNGE_THROTTLE_DAILY_LIMIT
    )

    return {
        "available": True,
        "error": None,
        "tier": raw.get("tier"),
        "character_count": character_count,
        "character_limit": character_limit,
        "remaining_characters": remaining_characters,
        "usage_percent": usage_percent,
        "estimated_paid_orders": estimated_paid_orders,
        "next_reset_unix": next_reset_unix,
        "next_reset_iso": next_reset_iso,
        "alert_level": alert_level,
        "alert_message": _alert_message(alert_level),
        "daily_free_lounge_tts_count": daily_count,
        "daily_free_lounge_tts_limit": LOUNGE_THROTTLE_DAILY_LIMIT,
        "lounge_throttle_remaining_threshold": LOUNGE_THROTTLE_REMAINING_THRESHOLD,
        "lounge_throttle_active": lounge_throttle_active,
    }


def lounge_cache_path(
    voice_id: str,
    model_id: str,
    text: str,
    cache_dir: Path | None = None,
) -> tuple[str, Path]:
    digest = hashlib.sha256(f"{voice_id}\n{model_id}\n{text}".encode("utf-8")).hexdigest()
    directory = cache_dir or (DATA_DIR / "audio")
    directory.mkdir(parents=True, exist_ok=True)
    return digest, directory / f"lounge_cache_{digest}.mp3"


def pick_lounge_preset(role: str, seed_text: str = "") -> str:
    options = LOUNGE_PRESETS.get(role) or LOUNGE_PRESETS["listener"]
    idx = hashlib.sha256(seed_text.encode("utf-8")).digest()[0] % len(options) if seed_text else 0
    return options[idx]


def should_throttle_lounge_tts(visitor_key: str | None = None, non_blocking: bool = False) -> tuple[bool, str]:
    """判斷包廂第 3 句是否應切換 0 點數預錄彩蛋。"""
    daily_count = get_daily_free_lounge_tts_count()
    if daily_count >= LOUNGE_THROTTLE_DAILY_LIMIT:
        return True, "daily_limit"
    if visitor_key and not is_first_lounge_voice_trigger(visitor_key):
        return True, "repeat_visitor"
    quota = get_elevenlabs_quota()
    if quota.get("available") and quota.get("remaining_characters") is not None:
        if int(quota["remaining_characters"]) <= LOUNGE_THROTTLE_REMAINING_THRESHOLD:
            return True, "low_quota"
    return False, "ok"
