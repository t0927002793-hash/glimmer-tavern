"""VIP 熟客長期記憶保險箱：異步記憶萃取、通行證合併、動態熟客問候。"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ai
from .config import settings
from .db import SessionLocal, UserMemory, utcnow

log = logging.getLogger("glimmer.memory")
TAIPEI_TZ = timezone(timedelta(hours=8))


def _dedup_list(existing: list[str], additions: list[str], limit: int = 8) -> list[str]:
    seen = {item.strip() for item in existing if isinstance(item, str) and item.strip()}
    merged = [item.strip() for item in existing if isinstance(item, str) and item.strip()]
    for item in additions:
        s = (item or "").strip() if isinstance(item, str) else ""
        if s and s not in seen:
            seen.add(s)
            merged.append(s)
    return merged[-limit:]


def _get_list(bucket: dict | None, key: str = "items") -> list[str]:
    if not isinstance(bucket, dict):
        return []
    val = bucket.get(key)
    return [x for x in val if isinstance(x, str) and x.strip()] if isinstance(val, list) else []


def get_memory(db: Session, *, visitor_id: str = "", role: str = "bartender", pass_code: str = "") -> UserMemory | None:
    vid = (visitor_id or "").strip()[:80]
    pcode = (pass_code or "").strip().upper()[:40]
    if pcode:
        mem = db.scalar(
            select(UserMemory).where(UserMemory.pass_code == pcode, UserMemory.role == role).order_by(UserMemory.updated_at.desc())
        )
        if mem:
            return mem
    if vid:
        return db.scalar(
            select(UserMemory).where(UserMemory.visitor_id == vid, UserMemory.role == role).order_by(UserMemory.updated_at.desc())
        )
    return None


def get_or_create_memory(
    db: Session, *, visitor_id: str, role: str = "bartender", pass_code: str = ""
) -> UserMemory:
    vid = (visitor_id or "").strip()[:80] or "anon"
    pcode = (pass_code or "").strip().upper()[:40] or None

    by_pass = (
        db.scalar(select(UserMemory).where(UserMemory.pass_code == pcode, UserMemory.role == role))
        if pcode
        else None
    )
    by_vid = db.scalar(select(UserMemory).where(UserMemory.visitor_id == vid, UserMemory.role == role))

    if by_pass and by_vid and by_pass.id != by_vid.id:
        _merge_memory_rows(by_pass, by_vid)
        db.delete(by_vid)
        by_pass.last_seen_at = utcnow()
        db.commit()
        db.refresh(by_pass)
        return by_pass

    if by_pass:
        if not by_pass.visitor_id or by_pass.visitor_id == "anon":
            by_pass.visitor_id = vid
        by_pass.last_seen_at = utcnow()
        db.commit()
        return by_pass

    if by_vid:
        if pcode and not by_vid.pass_code:
            by_vid.pass_code = pcode
        by_vid.last_seen_at = utcnow()
        db.commit()
        return by_vid

    mem = UserMemory(
        visitor_id=vid,
        pass_code=pcode,
        role=role,
        preferred_nickname="",
        habits_and_preferences={"items": []},
        life_context_and_events={"items": []},
        emotional_triggers={"items": []},
        memory_notes={"items": []},
        last_chat_summary="",
        last_seen_at=utcnow(),
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)
    return mem


def _merge_memory_rows(target: UserMemory, source: UserMemory) -> None:
    if not target.preferred_nickname and source.preferred_nickname:
        target.preferred_nickname = source.preferred_nickname
    target.habits_and_preferences = {
        "items": _dedup_list(_get_list(target.habits_and_preferences), _get_list(source.habits_and_preferences))
    }
    target.life_context_and_events = {
        "items": _dedup_list(_get_list(target.life_context_and_events), _get_list(source.life_context_and_events))
    }
    target.emotional_triggers = {
        "items": _dedup_list(_get_list(target.emotional_triggers), _get_list(source.emotional_triggers))
    }
    target.memory_notes = {
        "items": _dedup_list(_get_list(target.memory_notes), _get_list(source.memory_notes), limit=10)
    }
    if source.last_chat_summary and not target.last_chat_summary:
        target.last_chat_summary = source.last_chat_summary
    target.updated_at = utcnow()


def link_visitor_memory_to_pass(db: Session, visitor_id: str, pass_code: str) -> int:
    vid = (visitor_id or "").strip()[:80]
    pcode = (pass_code or "").strip().upper()[:40]
    if not vid or not pcode:
        return 0
    rows = list(db.scalars(select(UserMemory).where(UserMemory.visitor_id == vid)))
    merged_count = 0
    for row in rows:
        existing_pass = db.scalar(
            select(UserMemory).where(
                UserMemory.pass_code == pcode,
                UserMemory.role == row.role,
                UserMemory.id != row.id,
            )
        )
        if existing_pass:
            _merge_memory_rows(existing_pass, row)
            db.delete(row)
        else:
            row.pass_code = pcode
            row.updated_at = utcnow()
        merged_count += 1
    if merged_count:
        db.commit()
    return merged_count


def serialize_memory(mem: UserMemory | None, role: str = "bartender") -> dict:
    if mem is None:
        return {
            "role": role,
            "has_memories": False,
            "preferred_nickname": "",
            "habits": [],
            "life_events": [],
            "emotional_triggers": [],
            "memory_notes": [],
            "last_chat_summary": "",
            "last_seen_at": None,
        }
    habits = _get_list(mem.habits_and_preferences)
    events = _get_list(mem.life_context_and_events)
    triggers = _get_list(mem.emotional_triggers)
    notes = _get_list(mem.memory_notes)
    has_any = bool(mem.preferred_nickname or habits or events or notes or mem.last_chat_summary)
    return {
        "role": mem.role,
        "has_memories": has_any,
        "preferred_nickname": mem.preferred_nickname or "",
        "habits": habits,
        "life_events": events,
        "emotional_triggers": triggers,
        "memory_notes": notes,
        "last_chat_summary": mem.last_chat_summary or "",
        "last_seen_at": mem.last_seen_at.isoformat() if mem.last_seen_at else None,
    }


def format_memory_for_prompt(mem: UserMemory | None) -> str:
    if mem is None:
        return ""
    data = serialize_memory(mem, mem.role)
    if not data["has_memories"]:
        return ""
    parts: list[str] = ["【你私下默默記下的對方小檔案（像戀人一樣自然放在心上，切勿生硬背誦）】"]
    if data["preferred_nickname"]:
        parts.append(f"- 只屬於你們的專屬稱呼：{data['preferred_nickname']}")
    if data["habits"]:
        parts.append("- 他的小習慣與喜好：" + "、".join(data["habits"][-5:]))
    if data["life_events"]:
        parts.append("- 最近惦記的生活近況：" + "、".join(data["life_events"][-5:]))
    if data["emotional_triggers"]:
        parts.append("- 最吃哪一套安慰方式：" + "、".join(data["emotional_triggers"][-4:]))
    if data["last_chat_summary"]:
        parts.append(f"- 上次聊到這裡：{data['last_chat_summary'][:160]}")
    return "\n".join(parts)


def _heuristic_extract(text: str, role: str) -> dict:
    """快速本機萃取（無延遲／demo_mode／LLM 異常備援），確保關鍵習慣與稱呼一定被記下。"""
    nickname = ""
    m_nick = re.search(r"(?:叫我|喊我|我是|可以叫我)[「『\s]*([\u4e00-\u9fffA-Za-z0-9]{1,8})", text)
    if m_nick:
        cand = re.sub(r"(?:就好|就行|就可以|可以|吧|喔|哦|啦|呀)$", "", m_nick.group(1)).strip()
        if cand and cand not in ("一個", "真的", "覺得", "有點", "很累", "現在", "剛才", "其實"):
            nickname = cand

    habits: list[str] = []
    events: list[str] = []
    triggers: list[str] = []
    notes: list[str] = []

    if any(k in text for k in ("失眠", "睡不著", "熬夜", "還沒睡", "半夜")):
        habits.append("深夜容易睡不著，常在夜裡靜靜滑手機")
        notes.append("這麼晚都還睡不著，以後夜裡得盯著你早點休息才行。")
    if any(k in text for k in ("加班", "工作", "開會", "老闆", "主管", "專案", "下班")):
        events.append("最近工作節奏緊繃、常常忙到很晚才喘口氣")
        notes.append("明明扛了這麼多事累到不行，還總愛自己硬撐著不說。")
    if any(k in text for k in ("酒", "威士忌", "咖啡", "奶茶", "宵夜", "拉麵", "甜點")):
        m_drink = next((k for k in ("威士忌", "紅酒", "調酒", "咖啡", "奶茶", "宵夜", "拉麵", "甜點") if k in text), "微醺小酌")
        habits.append(f"深夜聊到 {m_drink} 會特別放鬆")
    if any(k in text for k in ("委屈", "好累", "壓力", "孤單", "難過", "想哭", "煩")):
        triggers.append("需要不說教的無條件偏愛與溫柔安撫")
        notes.append("心裡悶著委屈卻沒地方說，在我這裡不用再假裝堅強。")

    return {
        "preferred_nickname": nickname,
        "habits": habits,
        "life_events": events,
        "emotional_triggers": triggers,
        "memory_notes": notes,
        "last_chat_summary": text[:90],
    }


def quick_memory_hint(db: Session, mem: UserMemory, user_msg: str, turn_index: int) -> tuple[bool, str]:
    """即時輕量判斷是否觸發前端星光提示，並立即寫入立即可辨識的稱呼／習慣，不拖慢主回覆。"""
    ext = _heuristic_extract(user_msg, mem.role)
    changed = False
    if ext["preferred_nickname"] and ext["preferred_nickname"] != mem.preferred_nickname:
        mem.preferred_nickname = ext["preferred_nickname"]
        changed = True
    for field_name, items in (
        ("habits_and_preferences", ext["habits"]),
        ("life_context_and_events", ext["life_events"]),
        ("emotional_triggers", ext["emotional_triggers"]),
        ("memory_notes", ext["memory_notes"]),
    ):
        if items:
            cur = _get_list(getattr(mem, field_name))
            merged = _dedup_list(cur, items)
            if merged != cur:
                setattr(mem, field_name, {"items": merged})
                changed = True
    if changed or turn_index >= 3:
        mem.last_chat_summary = user_msg[:120]
        mem.last_seen_at = utcnow()
        mem.updated_at = utcnow()
        db.commit()
    role_spec = ai.LOUNGE_ROLES.get(mem.role, {})
    pronoun = "他" if role_spec.get("gender") == "male" else "她"
    if changed or turn_index in (3, 5):
        teaser = f"✨ {pronoun}剛把你的小習慣記在心裡了"
        return True, teaser
    return False, ""


def extract_and_merge_memory_sync(
    visitor_id: str,
    role: str,
    pass_code: str,
    history_turns: list[dict[str, str]],
    latest_user_msg: str,
    latest_reply: str,
) -> None:
    """背景非阻塞任務：呼叫極速模型萃取熟客記憶並合併寫入 user_memories。"""
    try:
        with SessionLocal() as db:
            mem = get_or_create_memory(db, visitor_id=visitor_id, role=role, pass_code=pass_code)
            if settings.demo_mode:
                ext = _heuristic_extract(latest_user_msg, role)
            else:
                convo_lines = [
                    f"{'客人' if t.get('role') == 'user' else '角色'}：{(t.get('content') or '')[:160]}"
                    for t in history_turns[-8:]
                ]
                convo_lines.append(f"客人：{latest_user_msg[:220]}")
                convo_lines.append(f"角色：{latest_reply[:220]}")
                prompt = (
                    "請從以下深夜包廂對話中，以極度精煉的台灣繁體中文萃取出值得角色默默記在心裡的細節，只回傳合法 JSON，不要任何多餘說明：\n"
                    '{"preferred_nickname":"若客人提到名字或希望被怎麼叫才填，否則空字串",'
                    '"habits":["作息/飲食/個性小習慣，最多2條"],'
                    '"life_events":["工作近況/心事/重要人物事件，最多2條"],'
                    '"emotional_triggers":["最受用的安慰方式，最多1條"],'
                    '"memory_notes":["用角色第一人稱溫柔私密口吻寫1句默默記下的筆記，30字內"],'
                    '"last_chat_summary":"一句話總結剛才聊到哪，45字內"}\n\n'
                    + "\n".join(convo_lines)
                )
                raw = ai._chat_completion_text(
                    [{"role": "user", "content": prompt}],
                    temperature=0.2,
                    max_tokens=320,
                )
                match = re.search(r"\{[\s\S]*\}", raw)
                ext = json.loads(match.group(0)) if match else _heuristic_extract(latest_user_msg, role)

            nick = (ext.get("preferred_nickname") or "").strip()[:60]
            if nick:
                mem.preferred_nickname = nick
            for col, key in (
                ("habits_and_preferences", "habits"),
                ("life_context_and_events", "life_events"),
                ("emotional_triggers", "emotional_triggers"),
                ("memory_notes", "memory_notes"),
            ):
                vals = ext.get(key)
                if isinstance(vals, list) and vals:
                    merged = _dedup_list(_get_list(getattr(mem, col)), [str(v) for v in vals])
                    setattr(mem, col, {"items": merged})
            summary = (ext.get("last_chat_summary") or "").strip()[:240]
            if summary:
                mem.last_chat_summary = summary
            mem.last_seen_at = utcnow()
            mem.updated_at = utcnow()
            db.commit()
    except Exception:
        log.warning("背景萃取熟客記憶略過", exc_info=True)


def generate_returning_greeting(db: Session, *, visitor_id: str, role: str, pass_code: str = "") -> dict:
    mem = get_memory(db, visitor_id=visitor_id, role=role, pass_code=pass_code)
    snap = serialize_memory(mem, role)
    if mem is None or not snap["has_memories"]:
        return {"is_returning": False, "greeting": "", "memory_snapshot": snap}

    now_tpe = datetime.now(TAIPEI_TZ)
    hour = now_tpe.hour
    time_label = (
        f"凌晨 {hour} 點多" if 0 <= hour < 5 else
        f"清晨 {hour} 點" if 5 <= hour < 9 else
        f"白天 {hour} 點" if 9 <= hour < 18 else
        f"晚上 {hour} 點" if 18 <= hour < 22 else
        f"深夜 {hour} 點多"
    )
    elapsed_hours = 0
    if mem.last_seen_at:
        elapsed_hours = max(0, int((utcnow() - mem.last_seen_at).total_seconds() // 3600))
    elapsed_desc = f"距離上次見面大約 {elapsed_hours} 小時" if elapsed_hours >= 1 else "剛才才聊過沒多久又推門進來了"

    nick = snap["preferred_nickname"]
    is_male = ai.LOUNGE_ROLES.get(role, {}).get("gender") == "male"

    if settings.demo_mode:
        call_name = f"{nick}，" if nick else ""
        if is_male:
            greeting = f"欸……{call_name}都{time_label}了怎麼還沒睡？角落那個專屬位子一直替你留著，上次那件事後來還好嗎？"
        else:
            greeting = f"嗯……{call_name}我就知道你這時間還會來找我嘛……位子一直替你留著喔，今天有沒有比上次輕鬆一點呀？"
        return {"is_returning": True, "greeting": greeting, "memory_snapshot": snap}

    try:
        role_prompt = ai.LOUNGE_ROLES.get(role, ai.LOUNGE_ROLES["bartender"])["prompt"]
        mem_ctx = format_memory_for_prompt(mem)
        user_prompt = (
            f"現在台北時間是 {now_tpe.strftime('%H:%M')}（{time_label}），{elapsed_desc}。\n"
            f"這位熟客剛推門回到微醺包廂。請用 1 到 2 句自然台灣深夜口語（25–55 字）主動迎上來打招呼："
            f"若有專屬稱呼請自然叫出來、輕輕念他這麼晚還沒睡或關心他現在的時段、自然延續上次聊過的心事，並讓他感覺角落專屬位子一直只留給他。"
        )
        greeting = ai._chat_completion_text(
            [
                {"role": "system", "content": role_prompt + "\n\n" + mem_ctx},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.85,
            max_tokens=160,
        )
        return {"is_returning": True, "greeting": greeting, "memory_snapshot": snap}
    except Exception:
        log.warning("熟客動態問候生成失敗，改用溫暖備援", exc_info=True)
        call_name = f"{nick}，" if nick else ""
        fallback = (
            f"欸……{call_name}都{time_label}了還醒著喔？吧檯最裡面那個位子一直替你留著，來坐吧，今天過得還好嗎？"
            if is_male
            else f"嗯……{call_name}都{time_label}了還不睡嘛……你的位子一直替你留著喔，快過來，今晚想跟我說什麼？"
        )
        return {"is_returning": True, "greeting": fallback, "memory_snapshot": snap}
