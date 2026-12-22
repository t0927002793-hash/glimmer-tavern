"""TWQR 轉帳截圖驗單規則。AI 只負責抄錄欄位，是否入帳一律由此處的程式規則決定。"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from .ai import ReceiptReading
from .config import settings
from .ledger import TAIPEI

MASK_CHARACTERS = "○◯〇OoＯ*＊XxＸ●"


@dataclass
class Decision:
    status: Literal["APPROVED", "PENDING_MANUAL", "REJECTED"]
    message: str
    txn_fingerprint: str | None = None
    txn_time: datetime | None = None


def _match_account(digits: str | None) -> bool | None:
    """True 吻合、False 矛盾、None 無法判斷。"""
    expected = settings.twqr_account_last5
    visible = re.sub(r"\D", "", digits or "")
    if not expected or len(visible) < 5:
        return None
    return visible[-5:] == expected


def _match_name(name: str | None) -> bool | None:
    expected = re.sub(r"\s", "", settings.twqr_account_name)
    visible = re.sub(r"\s", "", name or "")
    if not expected or not visible:
        return None
    if len(expected) != len(visible):
        return False
    literal = [(a, b) for a, b in zip(expected, visible) if b not in MASK_CHARACTERS]
    if any(a != b for a, b in literal):
        return False
    return True if len(literal) >= 2 else None


def parse_time(value: str | None) -> datetime | None:
    try:
        parsed = datetime.fromisoformat((value or "").strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=TAIPEI)
    return parsed.astimezone(timezone.utc)


def fingerprint(reference: str | None) -> str | None:
    normalized = re.sub(r"[^A-Z0-9]", "", (reference or "").upper())
    return f"ref:{normalized[:100]}" if len(normalized) >= 5 else None


def evaluate(reading: ReceiptReading | None, *, amount: int, order_created_at: datetime, now: datetime) -> Decision:
    if reading is None:
        return Decision("PENDING_MANUAL", "已收到截圖，將由專人確認付款")

    txn_time = parse_time(reading.transaction_time)
    txn_ref = fingerprint(reading.transaction_ref)

    def decide(status, message):
        return Decision(status, message, txn_ref, txn_time)

    if not reading.confidence >= settings.twqr_min_confidence:
        return decide("PENDING_MANUAL", "截圖不夠清晰，已轉由專人確認付款")

    # 高信心且明確不符 → 拒絕（管理員仍可在後台覆核）
    if not reading.is_transfer_receipt:
        return decide("REJECTED", "這不是轉帳結果畫面，請上傳顯示「交易成功」的截圖")
    if not reading.transaction_success:
        return decide("REJECTED", "畫面未顯示交易成功，請於轉帳完成後再截圖上傳")
    if reading.amount is not None and reading.amount != amount:
        return decide("REJECTED", f"轉帳金額與應付金額 NT${amount} 不符")
    account_match = _match_account(reading.payee_account_digits)
    name_match = _match_name(reading.payee_name)
    if account_match is False:
        return decide("REJECTED", "收款帳號不符，請確認轉入帳號末五碼")
    if txn_time and txn_time < order_created_at - timedelta(minutes=settings.twqr_window_before_minutes):
        return decide("REJECTED", "這筆交易早於訂單建立時間，請上傳本次訂單的轉帳截圖")

    # 任何欄位缺漏或有疑慮 → 人工，不自動放行
    latest = min(
        now + timedelta(minutes=10), order_created_at + timedelta(minutes=settings.twqr_window_after_minutes)
    )
    concerns = (
        reading.amount is None,
        not (account_match or name_match) or name_match is False,
        txn_time is None or txn_time > latest,
        txn_ref is None,
        reading.signs_of_editing,
    )
    if any(concerns):
        return decide("PENDING_MANUAL", "部分付款資訊需要確認，已轉由專人審核")
    return decide("APPROVED", "付款已確認")
