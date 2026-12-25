"""《微光酒館》核心 API。"""

import asyncio
import csv
import hmac
import io
import json
import logging
import secrets
import inspect
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

import base64
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from . import ai, elevenlabs_quota, memory_engine, newebpay, qr_image, twqr
from .config import AUDIO_DIR, DATA_DIR, RECEIPT_DIR, settings
from .db import (
    REVENUE_OWNER,
    LedgerEntry,
    NewebPayAttempt,
    Order,
    PaymentReceipt,
    SessionLocal,
    SevenDayPass,
    WalletAccount,
    get_db,
    init_db,
    is_sqlite,
    utcnow,
    EarlyBirdWaitlist,
    AppSetting,
    UserMemory,
)
from .ledger import (
    PLANS,
    TAIPEI,
    SettleResult,
    TransactionAlreadyUsed,
    random_code,
    reserve_pass_usage,
    settle_payment,
    verify_active_pass,
)
from .security import (
    ADMIN_COOKIE,
    ADMIN_TTL,
    ANON_COOKIE,
    authorized_order,
    client_ip,
    consume_dual_daily_quota,
    consume_free_trial_quota,
    consume_ip_daily_quota,
    create_admin_session,
    current_order,
    extract_client_ip,
    get_dual_daily_count,
    get_ip_daily_count,
    get_or_issue_anon_id,
    limiter,
    refund_dual_daily_quota,
    refund_free_trial_quota,
    refund_ip_daily_quota,
    read_image,
    require_admin,
    set_anon_cookie,
    sha256_hex,
    signed_audio_url,
    signed_lounge_audio_url,
    verify_anon_cookie_value,
    verify_line_id_token,
    verify_signed,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("glimmer")

CONSENT_VERSION = "2026-12-23"
MAX_RECEIPTS_PER_ORDER = 5
LOCKED_SECTIONS = ["深度底牌拆解", "對方的真實顧慮", "3 組複製貼上回訊", "45 秒專屬語音錦囊"]
NEWEBPAY_PENDING_MESSAGE = (
    "本站採用藍新金流（NewebPay）第三方安全支付（信用卡／ATM 虛擬帳號／超商代碼），金流通道開通作業中"
)
_tts_lock = threading.Lock()
_tts_stream_tokens: dict[str, tuple[float, str, str, str]] = {}
_tts_stream_lock = threading.Lock()


def _issue_tts_stream_token(script: str, voice_id: str, model_id: str) -> str:
    tok = secrets.token_urlsafe(18)
    now = time.monotonic()
    with _tts_stream_lock:
        expired = [k for k, v in _tts_stream_tokens.items() if now - v[0] > 120.0]
        for k in expired:
            _tts_stream_tokens.pop(k, None)
        _tts_stream_tokens[tok] = (now, script, voice_id, model_id)
    return tok


# --- 生命週期 -------------------------------------------------------------


def purge_receipts() -> None:
    """刪除超過保存期限且已結案的付款截圖原檔（帳務紀錄保留）。"""
    cutoff = utcnow() - timedelta(days=settings.receipt_retention_days)
    with SessionLocal() as db:
        expired = db.scalars(
            select(PaymentReceipt).where(
                PaymentReceipt.image_filename.is_not(None),
                PaymentReceipt.status.in_(("APPROVED", "REJECTED")),
                PaymentReceipt.created_at < cutoff,
            )
        ).all()
        for receipt in expired:
            (RECEIPT_DIR / receipt.image_filename).unlink(missing_ok=True)
            receipt.image_filename = None
        db.commit()


async def _purge_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(purge_receipts)
            await asyncio.to_thread(purge_pending_images)
        except Exception:
            log.exception("清除過期付款截圖失敗")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.check()
    init_db()
    if not settings.twqr_enabled:
        # 只走第三方金流時，啟動即清除資料庫內殘留的私人收款碼
        with SessionLocal() as db:
            if qr_image.remove(db):
                log.info("已清除資料庫內的舊收款碼")
    if not settings.admin_password:
        log.warning("尚未設定 ADMIN_PASSWORD，管理後台停用中")
    if settings.demo_mode:
        log.warning("DEMO_MODE 已啟用：分析為示範資料，付款截圖一律轉人工")
    task = asyncio.create_task(_purge_loop())
    # 服務啟動即預熱 LLM 與 ElevenLabs 對外連線，部署後第一通電話也不必付冷連線成本
    startup_warm = [
        asyncio.create_task(ai.warm_llm_connection()),
        asyncio.create_task(ai.warm_elevenlabs_http()),
    ]
    yield
    for t in startup_warm:
        t.cancel()
    task.cancel()


app = FastAPI(title="Glimmer Tavern API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
# 不掛載任何靜態目錄：收款碼與語音（付費內容）都由各自的端點提供


@app.middleware("http")
async def no_store(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/health")
@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"status": "ok"}


@app.get("/api/v1/health")
def health_v1():
    """輕量熱機端點：不查資料庫，秒回 200。"""
    return {"status": "ok"}


# --- 對話分析 -------------------------------------------------------------


REPLY_STYLES: tuple[tuple[str, str], ...] = (
    ("溫柔推進", "reply_gentle"),
    ("欲擒故縱", "reply_playful"),
    ("幽默台階", "reply_direct"),
)

_LOCKED_MASK_PLACEHOLDERS: tuple[str, ...] = (
    "這段關鍵收尾與節奏轉折已鎖定，解鎖完整報告後立即顯示可直接複製的高情商原文",
    "這段留白反問與拉回主導權的關鍵句已鎖定，解鎖後可查看完整內容與最佳傳送時機",
    "這段化解尷尬又保留退路的幽默台階已鎖定，解鎖後立即取得完整回訊與背後解析",
)


def _build_reply_previews(data: dict) -> list[dict[str, str]]:
    """未付款時只回傳每組回訊前 6–8 字與無關佔位字串，絕不下發真實後半句。"""
    previews: list[dict[str, str]] = []
    for idx, (style, key) in enumerate(REPLY_STYLES):
        raw_msg = ((data.get(key) or {}).get("message") or "").strip()
        if data.get("_stage") == "preview":
            # 免費初探只生成每組回訊開頭 6–8 字，直接作為預覽引子
            previews.append(
                {
                    "style": style,
                    "prefix": raw_msg[:8] or "先別急著",
                    "masked_tail": _LOCKED_MASK_PLACEHOLDERS[idx % len(_LOCKED_MASK_PLACEHOLDERS)],
                }
            )
            continue
        cut = min(7, max(6, len(raw_msg) // 3)) if len(raw_msg) > 8 else max(1, len(raw_msg) // 2)
        prefix = raw_msg[:cut] if raw_msg else "先別急著"
        previews.append(
            {
                "style": style,
                "prefix": prefix,
                "masked_tail": _LOCKED_MASK_PLACEHOLDERS[idx % len(_LOCKED_MASK_PLACEHOLDERS)],
            }
        )
    return previews


def order_view(db: Session, order: Order) -> dict:
    """唯一的訂單輸出點。未付款時完全不組裝付費欄位，回訊預覽僅下發開頭 6–8 字與佔位遮罩。"""
    data = order.analysis
    preview: dict = {
        "relationship_temperature": data["relationship_temperature"],
        "emotion_tags": data["emotion_tags"],
        "diagnosis": data["preview_diagnosis"],
        "power_dynamic": data.get("power_dynamic") or "",
        "fatal_minefield": data.get("fatal_minefield") or "",
        "hidden_clue_count": data.get("hidden_clue_count", 3),
        "teaser_hook": data.get("teaser_hook") or data["preview_diagnosis"],
        "has_compatibility_bonus": bool(data.get("compatibility_insight")),
        "safety_notice": data["safety_notice"],
    }
    if order.status != "PAID":
        preview["reply_previews"] = _build_reply_previews(data)
    view = {
        "order_no": order.order_no,
        "status": order.status,
        "plan_code": order.plan_code,
        "amount": order.amount,
        "preview": preview,
        "locked_sections": LOCKED_SECTIONS,
    }
    if order.status != "PAID":
        latest = db.scalar(
            select(PaymentReceipt)
            .where(PaymentReceipt.order_no == order.order_no)
            .order_by(PaymentReceipt.id.desc())
            .limit(1)
        )
        if latest:
            view["receipt"] = {"status": latest.status, "message": latest.message}
        return view

    if data.get("_stage") == "preview" or "overview" not in data:
        data = ensure_full_report(db, order)
    view["locked_sections"] = []
    view["advisor_persona"] = data.get("_advisor_persona") or "male"
    view["report"] = {
        "overview": data["overview"],
        "subtext_cards": data["subtext_cards"],
        "true_concerns": data["true_concerns"],
        "signal": data["signal"],
        "signal_reason": data["signal_reason"],
        "replies": [{"style": style, **data[key]} for style, key in REPLY_STYLES],
        "voice_script": data["voice_script"],
        "compatibility_insight": data.get("compatibility_insight"),
    }
    issued = db.scalar(select(SevenDayPass).where(SevenDayPass.source_order_no == order.order_no))
    if issued:
        view["pass"] = {
            "code": issued.code,
            "expires_at": issued.expires_at.isoformat(),
            "daily_limit": settings.pass_daily_limit,
        }
    return view


# --- 免費初探輕量化：完整報告延到解鎖後生成 --------------------------------

PENDING_DIR = DATA_DIR / "pending"
PENDING_TTL = timedelta(hours=24)  # 隱私權政策：聊天截圖僅供當次分析，24 小時內自動清除
_full_report_locks: dict[str, threading.Lock] = {}
_full_report_locks_guard = threading.Lock()


def _save_pending_images(order_no: str, pictures: list[tuple[bytes, str]]) -> None:
    """暫存壓縮後截圖供解鎖時補生成完整報告；失敗不影響免費初探。"""
    try:
        folder = PENDING_DIR / order_no
        folder.mkdir(parents=True, exist_ok=True)
        for idx, (content, _mime) in enumerate(pictures):
            (folder / f"{idx}.img").write_bytes(content)
    except Exception:
        log.exception("暫存截圖失敗 order=%s", order_no)


def _load_pending_images(order_no: str) -> list[tuple[bytes, str]]:
    folder = PENDING_DIR / order_no
    if not folder.is_dir():
        return []
    from .security import inspect_image

    pictures = []
    for path in sorted(folder.glob("*.img")):
        content = path.read_bytes()
        try:
            pictures.append((content, inspect_image(content)))
        except Exception:
            continue
    return pictures


def _drop_pending_images(order_no: str) -> None:
    folder = PENDING_DIR / order_no
    if folder.is_dir():
        for path in folder.glob("*"):
            path.unlink(missing_ok=True)
        folder.rmdir()


def purge_pending_images() -> None:
    if not PENDING_DIR.is_dir():
        return
    cutoff = time.time() - PENDING_TTL.total_seconds()
    for folder in PENDING_DIR.iterdir():
        try:
            if folder.is_dir() and folder.stat().st_mtime < cutoff:
                _drop_pending_images(folder.name)
        except OSError:
            continue


def _fallback_full_report(data: dict) -> dict:
    """截圖已清除且無法重看時，以免費初探內容組成完整報告，確保已付款訂單不會開不出報告。"""
    diagnosis = data.get("preview_diagnosis") or ""
    power = data.get("power_dynamic") or ""
    mine = data.get("fatal_minefield") or ""
    openers = {
        "reply_gentle": "先接住對方的感受，再用輕鬆的一句把話題往前帶，不逼問答案。",
        "reply_playful": "先留一點空白，用輕巧的反問把主導權拿回來，讓對方想接話。",
        "reply_direct": "用帶笑意的一句化解尷尬，順便給對方一個好接的台階。",
    }
    full = dict(data)
    full.update(
        {
            "overview": f"{diagnosis} {power}".strip(),
            "subtext_cards": [],
            "true_concerns": [mine] if mine else [],
            "signal": "YELLOW",
            "signal_reason": "先放慢節奏，避免照直覺追問或解釋，讓對方保有回應的空間。",
            "voice_script": f"{diagnosis} {power} {mine} 今晚先別急著把話說滿，留一點空白，反而更容易讓對方靠近。".strip(),
            "context_summary": diagnosis[:60],
        }
    )
    for key, message in openers.items():
        prefix = ((data.get(key) or {}).get("message") or "").strip()
        full[key] = {"message": (prefix + "，" + message) if prefix else message, "reason": "降低對方壓力，保留餘韻。", "timing": "今晚對方較放鬆的時段"}
    full.pop("_stage", None)
    full.pop("_inputs", None)
    return full


def ensure_full_report(db: Session, order: Order) -> dict:
    """已付款訂單若只有免費初探，補生成完整深度報告並存回資料庫。"""
    with _full_report_locks_guard:
        lock = _full_report_locks.setdefault(order.order_no, threading.Lock())
    with lock:
        db.refresh(order)
        data = order.analysis or {}
        if data.get("_stage") != "preview" and "overview" in data:
            return data
        inputs = data.get("_inputs") or {}
        pictures = _load_pending_images(order.order_no)
        full: dict | None = None
        if pictures:
            try:
                result = ai.analyze_chat(
                    pictures,
                    inputs.get("relationship", ""),
                    inputs.get("question", ""),
                    list(inputs.get("history") or []),
                    inputs.get("user_zodiac", ""),
                    inputs.get("partner_zodiac", ""),
                )
                full = result.model_dump(mode="json", exclude={"is_chat_screenshot"})
            except Exception:
                log.exception("解鎖補生成完整報告失敗 order=%s", order.order_no)
        if full is None:
            if pictures:
                raise HTTPException(503, "完整報告生成忙碌中，請稍後再重新整理一次")
            full = _fallback_full_report(data)
        full["_advisor_persona"] = data.get("_advisor_persona") or "male"
        order.analysis = full
        flag_modified(order, "analysis")
        db.commit()
        _drop_pending_images(order.order_no)
        return full


@app.post("/api/v1/analyze")
def analyze(
    request: Request,
    images: list[UploadFile] = File(...),
    relationship: str = Form("", max_length=60),
    question: str = Form("", max_length=300),
    user_zodiac: str = Form("", max_length=40),
    partner_zodiac: str = Form("", max_length=40),
    pass_code: str = Form("", max_length=40),
    line_id_token: str = Form("", max_length=4000),
    advisor_persona: str = Form("male", max_length=10),
    db: Session = Depends(get_db),
):
    persona = "female" if advisor_persona.strip().lower() == "female" else "male"
    if not 1 <= len(images) <= 3:
        raise HTTPException(400, "請上傳 1 到 3 張截圖")
    pictures = [read_image(image) for image in images]
    line_user_id = verify_line_id_token(line_id_token) if line_id_token else None

    ip = client_ip(request)
    active_pass = usage = None
    history: list[str] = []
    if pass_code.strip():
        limiter.hit(f"pass:{ip}", 60, 3600, "嘗試次數過多，請稍後再試")
        active_pass, usage = reserve_pass_usage(db, pass_code)
        previous = db.scalars(
            select(Order.analysis)
            .where(Order.pass_id == active_pass.id)
            .order_by(Order.created_at.desc())
            .limit(3)
        ).all()
        history = [item["context_summary"] for item in reversed(previous)]
        db.commit()
    quota_key: tuple[str, str] | None = None
    if active_pass is None:
        quota_key = consume_free_trial_quota(db, ip, settings.effective_free_trial_daily_limit)

    try:
        if active_pass is not None:
            # 通行證已付款：直接生成完整報告
            analysis = ai.analyze_chat(pictures, relationship.strip(), question.strip(), history, user_zodiac.strip(), partner_zodiac.strip())
            stored = analysis.model_dump(mode="json", exclude={"is_chat_screenshot"})
        else:
            # 免費初探：只生成輕量欄位，完整報告留到解鎖後
            preview = ai.analyze_preview(
                pictures, relationship.strip(), question.strip(), history, user_zodiac.strip(), partner_zodiac.strip(), persona
            )
            stored = preview.model_dump(mode="json", exclude={"is_chat_screenshot"})
            for key, opener in (
                ("reply_gentle", preview.reply_gentle_opener),
                ("reply_playful", preview.reply_playful_opener),
                ("reply_direct", preview.reply_direct_opener),
            ):
                stored[key] = {"message": (opener or "").strip()[:8]}
            stored["compatibility_insight"] = "pending" if (user_zodiac.strip() or partner_zodiac.strip()) else None
            stored["_stage"] = "preview"
            stored["_inputs"] = {
                "relationship": relationship.strip(),
                "question": question.strip(),
                "user_zodiac": user_zodiac.strip(),
                "partner_zodiac": partner_zodiac.strip(),
                "history": history,
            }
        stored["_advisor_persona"] = persona
    except Exception:
        if usage is not None:
            db.delete(usage)
            db.commit()
        if quota_key is not None:
            refund_free_trial_quota(db, *quota_key)
        raise

    token = secrets.token_urlsafe(32)
    now = utcnow()
    for _ in range(5):
        order = Order(
            order_no=f"GT{now.astimezone(TAIPEI):%Y%m%d}-{random_code(6)}",
            access_token_hash=sha256_hex(token),
            status="PENDING",
            analysis=stored,
            line_user_id=line_user_id,
            created_at=now,
        )
        if active_pass is not None:
            order.status = "PAID"
            order.pass_id = active_pass.id
            order.paid_channel = "PASS"
            order.paid_at = now
        db.add(order)
        try:
            db.flush()
            if active_pass is not None:
                account_id = db.scalar(select(WalletAccount.id).where(WalletAccount.owner_ref == REVENUE_OWNER))
                db.add(
                    LedgerEntry(
                        account_id=account_id,
                        ledger_type="CASH_TWD",
                        entry_type="PASS_UNLOCK",
                        order_no=order.order_no,
                        amount=0,
                        idempotency_key=f"unlock:{order.order_no}",
                    )
                )
            db.commit()
            break
        except IntegrityError:
            db.rollback()
    else:
        raise HTTPException(503, "系統忙碌中，請再試一次")
    if active_pass is None:
        _save_pending_images(order.order_no, ai.shrink_images(pictures))
    return {"access_token": token, "order": order_view(db, order)}


@app.get("/api/v1/orders/{order_no}")
def get_order(order: Order = Depends(current_order), db: Session = Depends(get_db)):
    return order_view(db, order)


# --- 結帳 -----------------------------------------------------------------


class CheckoutRequest(BaseModel):
    plan_code: Literal["SINGLE_199", "PASS_599"]
    agree_terms: bool


def twqr_panel(db: Session) -> dict:
    image = qr_image.current(db)
    return {
        "bank_name": settings.twqr_bank_name,
        "account_last5": settings.twqr_account_last5 or None,
        "account_name": settings.twqr_account_name or None,
        "image_url": image.url if image else None,
    }


@app.get(qr_image.ENDPOINT)
def twqr_qr_image(db: Session = Depends(get_db)):
    """結帳頁與後台共用的收款碼圖片；收款碼本來就要給付款人看，因此不需登入。"""
    if not settings.twqr_enabled:
        raise HTTPException(404, "尚未設定收款碼")
    image = qr_image.current(db)
    if image is None:
        raise HTTPException(404, "尚未設定收款碼")
    if image.redirect_url:
        return RedirectResponse(image.redirect_url, status_code=302)
    return Response(image.content, media_type=image.mime, headers={"X-Content-Type-Options": "nosniff"})


@app.post("/api/v1/orders/{order_no}/checkout")
def checkout(body: CheckoutRequest, order: Order = Depends(current_order), db: Session = Depends(get_db)):
    if not body.agree_terms:
        raise HTTPException(400, "請先閱讀並同意服務條款、隱私權政策與數位商品退款政策")
    amount = PLANS[body.plan_code]["amount"]
    now = utcnow()
    changed = db.execute(
        update(Order)
        .where(Order.order_no == order.order_no, Order.status == "PENDING")
        .values(plan_code=body.plan_code, amount=amount, consent_at=now, consent_version=CONSENT_VERSION)
    ).rowcount
    db.commit()
    if not changed:
        raise HTTPException(409, "訂單已付款或正在審核，無法變更方案")
    newebpay_ready = settings.newebpay_enabled and settings.newebpay_ready
    result = {
        "order_no": order.order_no,
        "plan_code": body.plan_code,
        "plan_name": PLANS[body.plan_code]["name"],
        "amount": amount,
        "mode": settings.payment_mode,
        "twqr": twqr_panel(db) if settings.twqr_enabled else None,
        "newebpay": newebpay_ready,
        "newebpay_ready": newebpay_ready,
    }
    # 藍新正式金鑰尚未填入：仍回 200，由前端顯示「金流通道開通作業中」
    if settings.newebpay_enabled and not newebpay_ready:
        result["status_message"] = NEWEBPAY_PENDING_MESSAGE
    return result


def require_payable(order: Order) -> tuple[str, int]:
    if order.status == "PAID":
        raise HTTPException(409, "這筆訂單已完成付款")
    if not order.consent_at or not order.plan_code or not order.amount:
        raise HTTPException(409, "請先選擇方案並同意條款")
    return order.plan_code, order.amount


# --- 通道 1：TWQR 截圖驗單 --------------------------------------------------


@app.post("/api/v1/payments/twqr/verify")
def verify_twqr(
    order_no: str = Form(..., max_length=32),
    image: UploadFile = File(...),
    x_access_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if not settings.twqr_enabled:
        raise HTTPException(403, "目前未開放此付款方式")
    order = authorized_order(db, order_no, x_access_token)
    plan_code, amount = require_payable(order)
    content, mime = read_image(image)
    digest = sha256_hex(content)

    if db.scalar(select(PaymentReceipt.id).where(PaymentReceipt.image_sha256 == digest)):
        raise HTTPException(409, "這張截圖已經使用過，無法重複驗證")
    submitted = db.scalar(select(func.count()).where(PaymentReceipt.order_no == order_no))
    if submitted >= MAX_RECEIPTS_PER_ORDER:
        raise HTTPException(429, "上傳次數已達上限，請聯絡客服協助確認付款")

    # 呼叫 AI 之前先以 UNIQUE 占用雜湊，並發重送同一張圖只有一個請求能繼續
    filename = f"{digest}.{mime.split('/')[1]}"
    receipt = PaymentReceipt(
        order_no=order_no, image_sha256=digest, plan_code=plan_code, amount=amount, image_filename=filename
    )
    db.add(receipt)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "這張截圖已經使用過，無法重複驗證") from exc
    (RECEIPT_DIR / filename).write_bytes(content)

    reading = ai.read_receipt((content, mime))
    decision = twqr.evaluate(reading, amount=amount, order_created_at=order.created_at, now=utcnow())
    receipt.ai_result = reading.model_dump(mode="json") if reading else None
    receipt.txn_time = decision.txn_time
    db.commit()

    if decision.status == "APPROVED":
        # 同金額、同交易時間但序號不同，可能是序號誤讀的重複交易，交由人工判斷
        lookalike = db.scalar(
            select(PaymentReceipt.id).where(
                PaymentReceipt.status == "APPROVED",
                PaymentReceipt.txn_time == decision.txn_time,
                PaymentReceipt.amount == amount,
                PaymentReceipt.txn_fingerprint != decision.txn_fingerprint,
            )
        )
        if lookalike:
            decision.status, decision.message = "PENDING_MANUAL", "部分付款資訊需要確認，已轉由專人審核"

    if decision.status == "APPROVED":
        try:
            settle_payment(
                db,
                order_no=order_no,
                plan_code=plan_code,
                amount=amount,
                channel="TWQR",
                payment_ref=digest,
                receipt_id=receipt.id,
                txn_fingerprint=decision.txn_fingerprint,
            )
        except TransactionAlreadyUsed:
            decision.status, decision.message = "REJECTED", "這筆轉帳交易已用於其他訂單，無法重複使用"

    if decision.status != "APPROVED":
        receipt.status, receipt.message = decision.status, decision.message
        if decision.status == "PENDING_MANUAL":
            db.execute(
                update(Order)
                .where(Order.order_no == order_no, Order.status == "PENDING")
                .values(status="PENDING_MANUAL")
            )
        db.commit()
    log.info("TWQR 驗單 order=%s result=%s", order_no, decision.status)
    db.expire_all()
    return {
        "result": decision.status,
        "message": decision.message,
        "order": order_view(db, db.get(Order, order_no)),
    }


# --- 通道 2：藍新金流 -------------------------------------------------------


class NewebPayCreate(BaseModel):
    order_no: str


@app.post("/api/v1/payments/newebpay/create")
def newebpay_create(
    body: NewebPayCreate, x_access_token: str | None = Header(default=None), db: Session = Depends(get_db)
):
    if not settings.newebpay_enabled:
        raise HTTPException(403, "目前未開放此付款方式")
    if not settings.newebpay_ready:
        raise HTTPException(503, "線上刷卡尚未設定完成，請改用其他付款方式")
    order = authorized_order(db, body.order_no, x_access_token)
    plan_code, amount = require_payable(order)
    if order.status == "PENDING_MANUAL":
        raise HTTPException(409, "轉帳截圖審核中，請勿重複付款")
    # 藍新訂單編號只接受英數與底線且不可重複，因此每次嘗試都產生新編號
    merchant_order_no = f"{order.order_no.replace('-', '_')}_{random_code(4)}"
    db.add(
        NewebPayAttempt(
            merchant_order_no=merchant_order_no, order_no=order.order_no, plan_code=plan_code, amount=amount
        )
    )
    db.commit()
    return newebpay.build_form(merchant_order_no, amount, PLANS[plan_code]["name"])


def process_newebpay(db: Session, trade_info: str, signature: str) -> str | None:
    """驗簽、核對並入帳；付款成功回傳站內訂單編號，付款未成功回傳 None。"""
    if not settings.newebpay_ready:
        raise HTTPException(503, "金流尚未設定")
    try:
        payload = newebpay.parse_callback(trade_info, signature)
    except newebpay.InvalidCallback as exc:
        log.warning("藍新回呼拒絕：%s", exc)
        raise HTTPException(400, "回呼驗證失敗") from exc

    result = payload["Result"]
    if payload.get("Status") != "SUCCESS":
        log.info("藍新付款未成功：%s", payload.get("Status"))
        return None
    attempt = db.get(NewebPayAttempt, str(result.get("MerchantOrderNo", "")))
    trade_no = str(result.get("TradeNo") or "")
    if attempt is None or not trade_no or str(result.get("Amt")) != str(attempt.amount):
        log.error("藍新回呼訂單或金額不符：%s", result.get("MerchantOrderNo"))
        raise HTTPException(400, "訂單或金額不符")
    outcome = settle_payment(
        db,
        order_no=attempt.order_no,
        plan_code=attempt.plan_code,
        amount=attempt.amount,
        channel="NEWEBPAY",
        payment_ref=trade_no,
    )
    if outcome is SettleResult.DUPLICATE_PAYMENT:
        log.error("訂單 %s 重複付款，需退款（藍新交易 %s）", attempt.order_no, trade_no)
    return attempt.order_no


@app.post("/api/v1/payments/newebpay/notify")
def newebpay_notify(
    TradeInfo: str = Form(...), TradeSha: str = Form(...), db: Session = Depends(get_db)  # noqa: N803
):
    process_newebpay(db, TradeInfo, TradeSha)
    return Response("OK", media_type="text/plain")


@app.post("/api/v1/payments/newebpay/return")
def newebpay_return(
    TradeInfo: str = Form(""), TradeSha: str = Form(""), db: Session = Depends(get_db)  # noqa: N803
):
    try:
        order_no = process_newebpay(db, TradeInfo, TradeSha)
    except HTTPException:
        order_no = None
    query = f"order={order_no}&payment=success" if order_no else "payment=failed"
    # 303：將藍新的 POST 轉為 GET，不在網址放任何權杖
    return RedirectResponse(f"{settings.site_url}/app?{query}", status_code=303)


# --- 語音錦囊 -------------------------------------------------------------


def _synthesize_persona(script: str, gender: str, voice: str, rate: str, pitch: str) -> bytes:
    """以選定角色聲線錄製；男聲服務偶發拒收時自動改用預設聲線，確保已付款用戶拿得到語音。"""
    last: Exception | None = None
    for _ in range(2):
        try:
            try:
                inspect.signature(ai.synthesize_speech).bind(script, voice=voice, rate=rate, pitch=pitch, gender=gender)
                return ai.synthesize_speech(script, voice=voice, rate=rate, pitch=pitch, gender=gender)
            except (ValueError, TypeError):
                pass
            try:
                inspect.signature(ai.synthesize_speech).bind(script, voice=voice, rate=rate, pitch=pitch)
            except (ValueError, TypeError):
                return ai.synthesize_speech(script)  # 測試替身或舊版只接受腳本參數
            return ai.synthesize_speech(script, voice=voice, rate=rate, pitch=pitch)
        except HTTPException as exc:
            last = exc
    if gender == "male":
        log.warning("男聲語音生成失敗，改用預設聲線")
        return ai.synthesize_speech(script)
    assert last is not None
    raise last


@app.post("/api/v1/orders/{order_no}/tts")
def create_tts(
    voice_gender: str = "",
    order: Order = Depends(current_order),
    db: Session = Depends(get_db),
):
    if order.status != "PAID":
        raise HTTPException(402, "完成付款後即可收聽語音錦囊")
    if order.analysis.get("_stage") == "preview" or "voice_script" not in order.analysis:
        ensure_full_report(db, order)
    gender = voice_gender.strip().lower()
    if gender not in ("male", "female"):
        gender = order.analysis.get("_advisor_persona") or "male"
    voice, rate, pitch = ai.VOICE_PROFILES[gender]
    path = AUDIO_DIR / f"{order.order_no}-{gender}.mp3"
    if not path.is_file():
        # 逐一生成並在鎖內重查，確保同一訂單不重複計費
        with _tts_lock:
            if not path.is_file():
                temporary = path.with_suffix(".part")
                try:
                    temporary.write_bytes(_synthesize_persona(order.analysis["voice_script"], gender, voice, rate, pitch))
                except Exception:
                    temporary.unlink(missing_ok=True)
                    raise
                temporary.replace(path)
    return {"audio_url": signed_audio_url(order.order_no, gender)}


@app.get("/api/v1/orders/{order_no}/audio")
def get_audio(order_no: str, expires: int, signature: str, download: bool = False, voice: str = ""):
    # <audio> 無法帶標頭，改用短效簽章網址；簽章只會發給已付款訂單
    if voice in ("male", "female"):
        valid = verify_signed(f"audio:{order_no}:{expires}:{voice}", expires, signature)
    else:
        valid = verify_signed(f"audio:{order_no}:{expires}", expires, signature)
    if not valid:
        raise HTTPException(403, "連結已失效，請重新整理頁面")
    path = AUDIO_DIR / (f"{order_no}-{voice}.mp3" if voice in ("male", "female") else f"{order_no}.mp3")
    if not path.is_file():
        path = AUDIO_DIR / f"{order_no}.mp3"
    if not path.is_file():
        for gender in ("male", "female"):
            candidate = AUDIO_DIR / f"{order_no}-{gender}.mp3"
            if candidate.is_file():
                path = candidate
                break
    if not path.is_file():
        raise HTTPException(404, "找不到語音檔")
    return FileResponse(
        path,
        media_type="audio/mpeg",
        filename=f"glimmer-{order_no}.mp3",
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": "private, max-age=3600"},
    )


# --- 管理後台 -------------------------------------------------------------


class AdminLogin(BaseModel):
    password: str


@app.post("/api/v1/admin/login")
def admin_login(body: AdminLogin, request: Request, response: Response):
    if not settings.admin_password:
        raise HTTPException(503, "尚未設定 ADMIN_PASSWORD，管理後台停用中")
    limiter.hit(f"admin:{client_ip(request)}", 10, 900, "嘗試次數過多，請 15 分鐘後再試")
    if not hmac.compare_digest(body.password.encode(), settings.admin_password.encode()):
        raise HTTPException(401, "密碼錯誤")
    response.set_cookie(
        ADMIN_COOKIE,
        create_admin_session(),
        max_age=ADMIN_TTL,
        httponly=True,
        samesite="strict",
        secure=settings.site_url.startswith("https://"),
        path="/api/v1/admin",
    )
    return {"ok": True}


@app.post("/api/v1/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie(ADMIN_COOKIE, path="/api/v1/admin")
    return {"ok": True}


@app.get("/api/v1/admin/overview", dependencies=[Depends(require_admin)])
def admin_overview(db: Session = Depends(get_db)):
    receipts = db.scalars(
        select(PaymentReceipt)
        # 待審核永遠排最前面，不會被較新的紀錄擠出清單
        .order_by(PaymentReceipt.status.in_(("PENDING_MANUAL", "PROCESSING")).desc(), PaymentReceipt.id.desc())
        .limit(100)
    ).all()
    paid_orders = db.scalar(
        select(func.count()).where(LedgerEntry.entry_type == "CASH_IN", LedgerEntry.ledger_type == "CASH_TWD")
    )
    duplicates = db.scalars(select(LedgerEntry).where(LedgerEntry.entry_type == "DUPLICATE_PAYMENT")).all()
    image = qr_image.current(db)
    return {
        "twqr_image": {"source": image.source, "url": image.url} if image else None,
        # 免費主機的硬碟重啟即清空，後台需明確警告訂單不會保留
        "ephemeral_storage": is_sqlite and settings.on_render,
        "revenue": db.scalar(select(WalletAccount.balance).where(WalletAccount.owner_ref == REVENUE_OWNER)),
        "paid_orders": paid_orders,
        "elevenlabs_quota": elevenlabs_quota.get_elevenlabs_quota(),
        "duplicates": [
            {"order_no": item.order_no, "amount": item.amount, "reference": item.idempotency_key}
            for item in duplicates
        ],
        "receipts": [
            {
                "id": item.id,
                "order_no": item.order_no,
                "plan_code": item.plan_code,
                "amount": item.amount,
                "status": item.status,
                "message": item.message,
                "ai_result": item.ai_result,
                "has_image": bool(item.image_filename),
                "created_at": item.created_at.isoformat(),
            }
            for item in receipts
        ],
    }


@app.get("/api/v1/admin/elevenlabs-quota", dependencies=[Depends(require_admin)])
def admin_elevenlabs_quota(refresh: bool = False):
    return elevenlabs_quota.get_elevenlabs_quota(force_refresh=refresh)


@app.delete("/api/v1/admin/twqr/qr-image", dependencies=[Depends(require_admin)])
def admin_delete_qr(request: Request, db: Session = Depends(get_db)):
    """徹底刪除資料庫內保存的收款碼圖片。"""
    removed = qr_image.remove(db)
    log.warning("收款碼已由後台刪除 ip=%s removed=%s", client_ip(request), removed)
    image = qr_image.current(db) if settings.twqr_enabled else None
    return {"removed": removed, "remaining_source": image.source if image else None}


@app.post("/api/v1/admin/twqr/image", dependencies=[Depends(require_admin)])
def admin_upload_qr(request: Request, image: UploadFile = File(...), db: Session = Depends(get_db)):
    content, _mime = read_image(image)
    qr_image.save(db, content)
    current = qr_image.current(db)
    # 收款碼決定錢進誰的帳戶，每次更換都留下紀錄
    log.warning("收款碼已由後台更換 ip=%s version=%s", client_ip(request), current.version)
    return {"source": current.source, "url": current.url}


def get_receipt(receipt_id: int, db: Session = Depends(get_db)) -> PaymentReceipt:
    receipt = db.get(PaymentReceipt, receipt_id)
    if receipt is None:
        raise HTTPException(404, "找不到這筆付款紀錄")
    return receipt


@app.get("/api/v1/admin/receipts/{receipt_id}/image", dependencies=[Depends(require_admin)])
def admin_receipt_image(receipt: PaymentReceipt = Depends(get_receipt)):
    path = RECEIPT_DIR / receipt.image_filename if receipt.image_filename else None
    if path is None or not path.is_file():
        raise HTTPException(404, "截圖已依保存期限刪除")
    return FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})


@app.post("/api/v1/admin/receipts/{receipt_id}/approve", dependencies=[Depends(require_admin)])
def admin_approve(receipt: PaymentReceipt = Depends(get_receipt), db: Session = Depends(get_db)):
    if receipt.status == "APPROVED":
        raise HTTPException(409, "這筆付款已經核准過")
    try:
        outcome = settle_payment(
            db,
            order_no=receipt.order_no,
            plan_code=receipt.plan_code,
            amount=receipt.amount,
            channel="TWQR",
            payment_ref=receipt.image_sha256,
            receipt_id=receipt.id,
            txn_fingerprint=twqr.fingerprint((receipt.ai_result or {}).get("transaction_ref")),
        )
    except TransactionAlreadyUsed as exc:
        raise HTTPException(409, "此交易序號已用於其他訂單，請勿重複放行") from exc
    return {"result": outcome}


@app.post("/api/v1/admin/receipts/{receipt_id}/reject", dependencies=[Depends(require_admin)])
def admin_reject(receipt: PaymentReceipt = Depends(get_receipt), db: Session = Depends(get_db)):
    changed = db.execute(
        update(PaymentReceipt)
        .where(PaymentReceipt.id == receipt.id, PaymentReceipt.status.in_(("PENDING_MANUAL", "PROCESSING")))
        .values(status="REJECTED", message="經人工確認未收到款項，請重新上傳或聯絡客服", reviewed_at=utcnow())
    ).rowcount
    if not changed:
        db.rollback()
        raise HTTPException(409, "這筆付款已經處理過")
    waiting = db.scalar(
        select(func.count()).where(
            PaymentReceipt.order_no == receipt.order_no, PaymentReceipt.status == "PENDING_MANUAL"
        )
    )
    if not waiting:
        db.execute(
            update(Order)
            .where(Order.order_no == receipt.order_no, Order.status == "PENDING_MANUAL")
            .values(status="PENDING")
        )
    db.commit()
    return {"result": "REJECTED"}


@app.get("/api/v1/admin/export/json", dependencies=[Depends(require_admin)])
def admin_export_json(db: Session = Depends(get_db)):
    now = utcnow().astimezone(TAIPEI)
    orders = db.scalars(select(Order).order_by(Order.created_at.desc())).all()
    passes = db.scalars(select(SevenDayPass).order_by(SevenDayPass.id.desc())).all()
    receipts = db.scalars(select(PaymentReceipt).order_by(PaymentReceipt.id.desc())).all()
    accounts = db.scalars(select(WalletAccount).order_by(WalletAccount.id.asc())).all()
    ledger = db.scalars(select(LedgerEntry).order_by(LedgerEntry.id.desc())).all()
    payload = {
        "exported_at": now.isoformat(),
        "database": "sqlite" if is_sqlite else "postgresql",
        "summary": {
            "orders_count": len(orders),
            "passes_count": len(passes),
            "receipts_count": len(receipts),
            "ledger_entries_count": len(ledger),
            "revenue": db.scalar(select(WalletAccount.balance).where(WalletAccount.owner_ref == REVENUE_OWNER)) or 0,
        },
        "orders": [
            {
                "order_no": o.order_no,
                "status": o.status,
                "plan_code": o.plan_code,
                "amount": o.amount,
                "paid_channel": o.paid_channel,
                "pass_id": o.pass_id,
                "consent_version": o.consent_version,
                "consent_at": o.consent_at.isoformat() if o.consent_at else None,
                "paid_at": o.paid_at.isoformat() if o.paid_at else None,
                "created_at": o.created_at.isoformat() if o.created_at else None,
            }
            for o in orders
        ],
        "passes": [
            {
                "id": p.id,
                "code": p.code,
                "source_order_no": p.source_order_no,
                "starts_at": p.starts_at.isoformat(),
                "expires_at": p.expires_at.isoformat(),
                "created_at": p.created_at.isoformat(),
            }
            for p in passes
        ],
        "receipts": [
            {
                "id": r.id,
                "order_no": r.order_no,
                "plan_code": r.plan_code,
                "amount": r.amount,
                "status": r.status,
                "message": r.message,
                "txn_time": r.txn_time.isoformat() if r.txn_time else None,
                "ai_result": r.ai_result,
                "created_at": r.created_at.isoformat(),
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            }
            for r in receipts
        ],
        "wallet_accounts": [
            {"id": a.id, "owner_ref": a.owner_ref, "ledger_type": a.ledger_type, "balance": a.balance}
            for a in accounts
        ],
        "ledger_entries": [
            {
                "id": e.id,
                "account_id": e.account_id,
                "ledger_type": e.ledger_type,
                "entry_type": e.entry_type,
                "order_no": e.order_no,
                "amount": e.amount,
                "idempotency_key": e.idempotency_key,
                "created_at": e.created_at.isoformat(),
            }
            for e in ledger
        ],
    }
    filename = f"glimmer-tavern-backup-{now:%Y%m%d}.json"
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/v1/admin/export/csv", dependencies=[Depends(require_admin)])
def admin_export_csv(db: Session = Depends(get_db)):
    now = utcnow().astimezone(TAIPEI)
    orders = db.scalars(select(Order).order_by(Order.created_at.desc())).all()
    passes_by_order = {
        p.source_order_no: p.code for p in db.scalars(select(SevenDayPass)).all()
    }
    receipts_by_order: dict[str, list[PaymentReceipt]] = {}
    for r in db.scalars(select(PaymentReceipt).order_by(PaymentReceipt.id.desc())).all():
        receipts_by_order.setdefault(r.order_no, []).append(r)
    ledger_by_order: dict[str, list[LedgerEntry]] = {}
    for e in db.scalars(select(LedgerEntry).order_by(LedgerEntry.id.desc())).all():
        if e.order_no:
            ledger_by_order.setdefault(e.order_no, []).append(e)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "訂單編號",
            "狀態",
            "方案",
            "金額(TWD)",
            "付款管道",
            "付款時間",
            "7日通行碼",
            "最新憑證狀態",
            "帳本入帳筆數",
            "帳本金額合計",
            "建立時間",
        ]
    )
    for o in orders:
        r_list = receipts_by_order.get(o.order_no, [])
        l_list = ledger_by_order.get(o.order_no, [])
        writer.writerow(
            [
                o.order_no,
                o.status,
                o.plan_code or "",
                o.amount if o.amount is not None else "",
                o.paid_channel or "",
                o.paid_at.astimezone(TAIPEI).isoformat() if o.paid_at else "",
                passes_by_order.get(o.order_no, ""),
                r_list[0].status if r_list else "",
                len(l_list),
                sum(e.amount for e in l_list),
                o.created_at.astimezone(TAIPEI).isoformat() if o.created_at else "",
            ]
        )
    filename = f"glimmer-tavern-ledger-{now:%Y%m%d}.csv"
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- 微醺包廂（一對一情境陪聊與對話演練） -----------------------------------


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class LoungeChatRequest(BaseModel):
    role: Literal["bartender", "listener", "crush_sim"]
    message: str
    history: list[ChatTurn] = []
    target_sample: str = ""
    pass_code: str = ""
    visitor_id: str = ""
    voice_call: bool = False


class LoungePassVerifyRequest(BaseModel):
    pass_code: str
    visitor_id: str = ""


class LoungeGreetingRequest(BaseModel):
    role: Literal["bartender", "listener", "crush_sim"] = "bartender"
    visitor_id: str = ""
    pass_code: str = ""


PASS_COOKIE_NAME = "glimmer_pass"
PASS_COOKIE_MAX_AGE = 365 * 24 * 3600


def _extract_pass_code(explicit: str, req_or_ws: Request | WebSocket) -> tuple[str, bool]:
    """依序從明確欄位、X-Pass-Code Header、Query 參數、glimmer_pass Cookie 讀取通行碼。
    回傳 (normalized_code, is_explicit)。
    """
    cleaned = (explicit or "").strip().upper()[:40]
    if cleaned:
        return cleaned, True
    hdr = (req_or_ws.headers.get("x-pass-code") or "").strip().upper()[:40]
    if hdr:
        return hdr, True
    qp = (
        req_or_ws.query_params.get("pass_code")
        or req_or_ws.query_params.get("pass")
        or ""
    ).strip().upper()[:40]
    if qp:
        return qp, True
    ck = (req_or_ws.cookies.get(PASS_COOKIE_NAME) or "").strip().upper()[:40]
    if ck:
        return ck, False
    return "", False


def _set_pass_cookie(response: Response, code: str, request: Request) -> None:
    is_https = (
        request.url.scheme == "https"
        or (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower() == "https"
    )
    response.set_cookie(
        key=PASS_COOKIE_NAME,
        value=code.strip().upper(),
        max_age=PASS_COOKIE_MAX_AGE,
        path="/",
        samesite="lax",
        secure=is_https,
        httponly=False,
    )


@app.get("/api/v1/lounge/status")
def lounge_status(request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    anon_id, new_anon_cookie = get_or_issue_anon_id(request)
    set_anon_cookie(response, new_anon_cookie, secure=(request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"))
    limit = settings.lounge_free_messages_per_ip_per_day
    used = get_dual_daily_count(db, "lounge", ip, anon_id)
    has_active_pass = False
    active_code = ""
    is_permanent = False
    candidate, _ = _extract_pass_code("", request)
    if candidate:
        try:
            active = verify_active_pass(db, candidate)
            has_active_pass = True
            active_code = active.code
            is_permanent = bool(_manual_meta(db, active.code).get("is_permanent"))
        except HTTPException:
            pass
    return {
        "free_limit": limit,
        "used_count": used,
        "remaining_free": max(0, limit - used),
        "has_active_pass": has_active_pass,
        "pass_code": active_code,
        "is_permanent": is_permanent,
        "roles": [
            {"id": spec["id"], "name": spec["name"], "subtitle": spec["subtitle"]}
            for spec in ai.LOUNGE_ROLES.values()
        ],
    }


@app.get("/api/v1/lounge/memory")
def lounge_get_memory(
    request: Request,
    visitor_id: str = "",
    role: Literal["bartender", "listener", "crush_sim"] = "bartender",
    pass_code: str = "",
    db: Session = Depends(get_db),
):
    effective_pass, _ = _extract_pass_code(pass_code, request)
    mem = memory_engine.get_memory(db, visitor_id=visitor_id, role=role, pass_code=effective_pass)
    return memory_engine.serialize_memory(mem, role)


@app.post("/api/v1/lounge/greeting")
def lounge_greeting(body: LoungeGreetingRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    _, new_anon_cookie = get_or_issue_anon_id(request)
    set_anon_cookie(response, new_anon_cookie, secure=(request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"))
    effective_pass, _ = _extract_pass_code(body.pass_code, request)
    return memory_engine.generate_returning_greeting(
        db, visitor_id=body.visitor_id, role=body.role, pass_code=effective_pass
    )



MANUAL_PASS_PLANS = {
    "seven_day": {"hours": 168, "label": "7 日專屬包廂通行碼（NT$599）"},
    "single_night": {"hours": 24, "label": "單晚微光特調解鎖碼（NT$199）"},
    "vip_black": {
        "hours": None,
        "label": "♾️ 永久 VIP 黑卡（全角色通用）",
        "is_permanent": True,
        "voice_daily_limit": 20,
    },
}

VIP_BLACK_EXPIRES_AT = datetime(2099, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
PASS_VOICE_DAILY_LIMIT = 20
PASS_VOICE_QUOTA_NOTICE = "今天的語音陪伴已經陪你說滿 20 回合了，先用文字慢慢聊，明天台灣時間 00:00 後語音會自動回滿，我一直都在。"


def _taipei_today() -> str:
    return datetime.now(TAIPEI).strftime("%Y-%m-%d")


def _pass_stats(db: Session, code: str) -> dict:
    row = db.get(AppSetting, f"pass_stats:{code}")
    if row is None:
        return {}
    try:
        return json.loads(row.value)
    except ValueError:
        return {}


def _save_pass_stats(db: Session, code: str, stats: dict) -> None:
    row = db.get(AppSetting, f"pass_stats:{code}")
    value = json.dumps(stats, ensure_ascii=False)
    if row is None:
        db.add(AppSetting(key=f"pass_stats:{code}", value=value))
    else:
        row.value = value


def _today_voice_turns(stats: dict) -> int:
    return int(stats.get("today_voice_turns", 0)) if stats.get("voice_date") == _taipei_today() else 0


def _lounge_warmth(user_turns: int) -> int:
    # 與 /lounge 前端一致：持通行碼者從 52° 起，每輪 +6°，上限 92°
    return min(92, 52 + max(0, user_turns) * 6)


class ManualPassRequest(BaseModel):
    plan: Literal["seven_day", "single_night", "vip_black"]
    note: str = Field(default="", max_length=120)


def _manual_meta(db: Session, code: str) -> dict:
    row = db.get(AppSetting, f"manual_pass:{code}")
    if row is None:
        return {}
    try:
        return json.loads(row.value)
    except ValueError:
        return {}


@app.post("/api/v1/admin/passes/manual", dependencies=[Depends(require_admin)])
def admin_issue_manual_pass(body: ManualPassRequest, db: Session = Depends(get_db)):
    """金流審核期間的私密接單備案：後台手動核發 7 日（168 小時）或單晚（24 小時）通行碼。"""
    plan = MANUAL_PASS_PLANS[body.plan]
    now = utcnow()
    for _ in range(10):
        code = "GLIMMER-" + "-".join(random_code(4) for _ in range(4))
        if db.scalar(select(SevenDayPass).where(SevenDayPass.code == code)) is None:
            break
    is_permanent = bool(plan.get("is_permanent"))
    row = SevenDayPass(
        code=code,
        source_order_no="MANUAL-" + secrets.token_hex(10).upper(),
        starts_at=now,
        expires_at=VIP_BLACK_EXPIRES_AT if is_permanent else now + timedelta(hours=plan["hours"]),
    )
    db.add(row)
    db.add(AppSetting(
        key=f"manual_pass:{code}",
        value=json.dumps({
            "plan": body.plan,
            "hours": plan["hours"],
            "label": plan["label"],
            "note": body.note.strip(),
            "is_permanent": is_permanent,
            "voice_daily_limit": plan.get("voice_daily_limit", PASS_VOICE_DAILY_LIMIT),
        }, ensure_ascii=False),
    ))
    db.commit()
    return {
        "code": code,
        "plan": body.plan,
        "label": plan["label"],
        "hours": plan["hours"],
        "note": body.note.strip(),
        "is_permanent": is_permanent,
        "voice_daily_limit": plan.get("voice_daily_limit", PASS_VOICE_DAILY_LIMIT),
        "starts_at": row.starts_at.isoformat(),
        "expires_at": row.expires_at.isoformat(),
    }


@app.get("/api/v1/admin/passes/manual", dependencies=[Depends(require_admin)])
def admin_list_manual_passes(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(SevenDayPass).where(SevenDayPass.source_order_no.like("MANUAL-%")).order_by(SevenDayPass.id.desc()).limit(30)
    ).all()
    now = utcnow()
    items = []
    for r in rows:
        meta = _manual_meta(db, r.code)
        stats = _pass_stats(db, r.code)
        role_counts = stats.get("role_counts") or {}
        primary_role = max(role_counts, key=role_counts.get) if role_counts else None
        mems = db.scalars(select(UserMemory).where(UserMemory.pass_code == r.code)).all()
        nickname = ""
        habits: list[str] = []
        for m in sorted(mems, key=lambda m: m.updated_at or m.created_at, reverse=True):
            if not nickname and m.preferred_nickname:
                nickname = m.preferred_nickname
            for h in memory_engine._get_list(m.habits_and_preferences):
                if h not in habits:
                    habits.append(h)
        limit = int(meta.get("voice_daily_limit") or PASS_VOICE_DAILY_LIMIT)
        items.append({
            "is_permanent": bool(meta.get("is_permanent")),
            "telemetry": {
                "last_active_at": stats.get("last_active_at"),
                "primary_role": primary_role,
                "role_counts": role_counts,
                "total_text_turns": int(stats.get("total_text_turns", 0)),
                "voice_date": _taipei_today(),
                "today_voice_turns": _today_voice_turns(stats),
                "voice_daily_limit": limit,
                "warmth_degree": stats.get("warmth_degree"),
            },
            "memory_preview": {
                "preferred_nickname": nickname,
                "habit_count": len(habits),
                "habit_summary": "、".join(h[:18] for h in habits[:3]),
                "memory_rows": len(mems),
            },
            "code": r.code,
            "plan": meta.get("plan"),
            "label": meta.get("label"),
            "hours": meta.get("hours"),
            "note": meta.get("note", ""),
            "starts_at": r.starts_at.isoformat(),
            "expires_at": r.expires_at.isoformat(),
            "active": r.expires_at > now,
        })
    return {"items": items}

@app.post("/api/v1/lounge/verify-pass")
@app.post("/api/v1/pass/verify")
def lounge_verify_pass(
    body: LoungePassVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    limiter.hit(f"pass:{client_ip(request)}", 60, 3600, "嘗試次數過多，請稍後再試")
    active = verify_active_pass(db, body.pass_code)
    if body.visitor_id.strip():
        memory_engine.link_visitor_memory_to_pass(db, body.visitor_id, active.code)
    _set_pass_cookie(response, active.code, request)
    meta = _manual_meta(db, active.code)
    return {
        "valid": True,
        "code": active.code,
        "expires_at": active.expires_at.isoformat(),
        "plan": meta.get("plan"),
        "is_permanent": bool(meta.get("is_permanent")),
    }


@app.post("/api/v1/lounge/chat")
def lounge_chat_endpoint(
    body: LoungeChatRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "請輸入想說的話")
    if len(message) > 500:
        raise HTTPException(400, "單則訊息請控制在 500 字以內")

    ip = client_ip(request)
    anon_id, new_anon_cookie = get_or_issue_anon_id(request)
    set_anon_cookie(response, new_anon_cookie, secure=(request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"))
    limit = settings.lounge_free_messages_per_ip_per_day
    unlocked_by_pass = False
    quota_keys: list[tuple[str, str]] = []
    voice_free_quota_keys: list[tuple[str, str]] = []
    msg_index = 0

    effective_pass, is_explicit_pass = _extract_pass_code(body.pass_code, request)
    if effective_pass:
        if is_explicit_pass:
            limiter.hit(f"pass:{ip}", 60, 3600, "嘗試次數過多，請稍後再試")
            active_pass = verify_active_pass(db, effective_pass)
            unlocked_by_pass = True
            effective_pass = active_pass.code
            msg_index = len([t for t in body.history if t.role == "user"]) + 1
        else:
            try:
                active_pass = verify_active_pass(db, effective_pass)
                unlocked_by_pass = True
                effective_pass = active_pass.code
                msg_index = len([t for t in body.history if t.role == "user"]) + 1
            except HTTPException:
                effective_pass = ""

    if not unlocked_by_pass:
        # 免費語音通話必須先驗 2 句語音上限，未通過直接回 402，嚴禁預扣文字試聊額度或空打 LLM
        if body.voice_call:
            free_call_detail = {
                "message": "免費語音通話體驗已達 2 句上限，升級 NT$599 七日數位陪伴通行證即可每日暢享深夜語音電話！",
                "paywall_required": True,
                "free_limit": 2,
                "used_count": 2,
            }
            voice_free_quota_keys, _ = consume_dual_daily_quota(
                db, "lounge_call_free", ip, anon_id, 2, status_code=402, detail=free_call_detail
            )
        paywall_detail = {
            "message": f"今日 {limit} 句免費試聊已用完，升級 NT$599 七日數位陪伴通行證即可無限暢聊微醺包廂！",
            "paywall_required": True,
            "free_limit": limit,
            "used_count": limit,
        }
        try:
            quota_keys, msg_index = consume_dual_daily_quota(
                db, "lounge", ip, anon_id, limit, status_code=402, detail=paywall_detail
            )
        except HTTPException:
            if voice_free_quota_keys:
                refund_dual_daily_quota(db, voice_free_quota_keys)
            raise

    vid = body.visitor_id.strip()[:80]
    pcode = effective_pass if unlocked_by_pass else ""
    mem = (
        memory_engine.get_or_create_memory(db, visitor_id=vid or pcode, role=body.role, pass_code=pcode)
        if (vid or pcode)
        else None
    )
    mem_ctx = memory_engine.format_memory_for_prompt(mem) if mem is not None else ""
    history_payload = [{"role": t.role, "content": t.content} for t in body.history[-15:]]

    try:
        try:
            inspect.signature(ai.lounge_chat).bind(
                body.role,
                message,
                history_payload,
                body.target_sample.strip(),
                memory_context=mem_ctx,
                voice_call=body.voice_call,
            )
            reply = ai.lounge_chat(
                body.role,
                message,
                history_payload,
                body.target_sample.strip(),
                memory_context=mem_ctx,
                voice_call=body.voice_call,
            )
        except (ValueError, TypeError):
            try:
                inspect.signature(ai.lounge_chat).bind(
                    body.role, message, history_payload, body.target_sample.strip(), memory_context=mem_ctx
                )
                reply = ai.lounge_chat(
                    body.role, message, history_payload, body.target_sample.strip(), memory_context=mem_ctx
                )
            except (ValueError, TypeError):
                reply = ai.lounge_chat(body.role, message, history_payload, body.target_sample.strip())
    except Exception:
        if quota_keys:
            refund_dual_daily_quota(db, quota_keys)
        if voice_free_quota_keys:
            refund_dual_daily_quota(db, voice_free_quota_keys)
        raise

    # 語音通話模式防刷爆安全閥：免費訪客每日最多 2 句語音通話體驗（已於前置階段扣驗，402 不誤扣文字額度）；已付費通行證每日最多 30 句動態語音，超過或低於 15,000 點自動切預錄百搭彩蛋
    voice_call_allowed = False
    voice_call_force_preset = False
    if body.voice_call:
        if unlocked_by_pass:
            paid_call_used = get_ip_daily_count(db, "lounge_call_paid", ip)
            if paid_call_used < 30:
                consume_ip_daily_quota(db, "lounge_call_paid", ip, 30, status_code=429, detail="今日語音通話次數已達上限")
                voice_call_allowed = True
            else:
                voice_call_allowed = True
                voice_call_force_preset = True
        else:
            voice_call_allowed = True

    pass_voice_quota_exhausted = False
    pass_voice_turn_counted = False
    if unlocked_by_pass and pcode and body.voice_call:
        stats = _pass_stats(db, pcode)
        if _today_voice_turns(stats) >= PASS_VOICE_DAILY_LIMIT:
            pass_voice_quota_exhausted = True
            voice_call_allowed = False
        else:
            pass_voice_turn_counted = True

    # 免費試聊第 3 句短語音 或 語音通話模式：優先命中 SHA-256 磁碟快取（0 扣點），低點數或達日限自動切換預錄百搭彩蛋
    audio_url: str | None = None
    if (not unlocked_by_pass and msg_index == 3) or voice_call_allowed:
        clip_id = secrets.token_hex(12)
        role_spec = ai.LOUNGE_ROLES[body.role]
        voice = role_spec["voice"]
        role_gender = role_spec.get("gender", "female")
        short_script = reply.replace("【吧檯教練小提示】", "，").strip()[:95]
        visitor_key = quota_keys[0][0] if quota_keys else ip
        try:
            cache_voice = ai._resolve_elevenlabs_voice_id(voice=voice, gender=role_gender, role=body.role)
        except TypeError:
            cache_voice = ai._resolve_elevenlabs_voice_id(voice=voice, gender=role_gender)
        _, cache_file = elevenlabs_quota.lounge_cache_path(cache_voice, settings.elevenlabs_model_id, short_script)
        try:
            if body.voice_call and not voice_call_force_preset:
                throttled, throttle_reason = elevenlabs_quota.should_throttle_lounge_tts(
                    visitor_key=visitor_key, non_blocking=True
                )
                if throttled:
                    log.info("語音通話切換預錄百搭彩蛋（reason=%s, role=%s）", throttle_reason, body.role)
                    audio_url = elevenlabs_quota.pick_lounge_preset(body.role, seed_text=f"{visitor_key}:{short_script}")
                else:
                    call_model = settings.elevenlabs_voice_call_model_id or "eleven_flash_v2_5"
                    tok = _issue_tts_stream_token(short_script, cache_voice, call_model)
                    if not unlocked_by_pass:
                        elevenlabs_quota.increment_daily_free_lounge_tts_count()
                    audio_url = f"/api/v1/lounge/tts-stream?token={tok}"
            elif cache_file.is_file() and cache_file.stat().st_size > 0:
                path = AUDIO_DIR / f"lounge-{clip_id}.mp3"
                tmp = path.with_suffix(".part")
                tmp.write_bytes(cache_file.read_bytes())
                tmp.replace(path)
                audio_url = signed_lounge_audio_url(clip_id)
            else:
                throttled, throttle_reason = elevenlabs_quota.should_throttle_lounge_tts(visitor_key=visitor_key)
                if voice_call_force_preset:
                    throttled, throttle_reason = True, "paid_daily_voice_cap"
                if throttled:
                    log.info("微醺包廂第 3 句切換預錄百搭彩蛋（reason=%s, role=%s）", throttle_reason, body.role)
                    audio_url = elevenlabs_quota.pick_lounge_preset(body.role, seed_text=f"{visitor_key}:{short_script}")
                else:
                    with _tts_lock:
                        try:
                            try:
                                audio_bytes = ai.synthesize_speech(short_script, voice=voice, gender=role_gender, role=body.role)
                            except TypeError:
                                audio_bytes = ai.synthesize_speech(short_script, voice=voice, gender=role_gender)
                        except (ValueError, TypeError):
                            audio_bytes = ai.synthesize_speech(short_script, voice=voice)
                        tmp_cache = cache_file.with_suffix(".part")
                        tmp_cache.write_bytes(audio_bytes)
                        tmp_cache.replace(cache_file)
                        path = AUDIO_DIR / f"lounge-{clip_id}.mp3"
                        tmp = path.with_suffix(".part")
                        tmp.write_bytes(audio_bytes)
                        tmp.replace(path)
                    if not unlocked_by_pass:
                        elevenlabs_quota.increment_daily_free_lounge_tts_count()
                        if not body.voice_call:
                            elevenlabs_quota.mark_lounge_voice_triggered(visitor_key)
                    audio_url = signed_lounge_audio_url(clip_id)
        except Exception:
            log.warning("微醺包廂第 3 句短語音生成略過，切換預錄彩蛋", exc_info=True)
            audio_url = elevenlabs_quota.pick_lounge_preset(body.role, seed_text=f"{visitor_key}:{short_script}")

    if unlocked_by_pass and pcode:
        try:
            stats = _pass_stats(db, pcode)
            today = _taipei_today()
            used = _today_voice_turns(stats)
            if pass_voice_turn_counted and audio_url:
                used += 1
            role_counts = dict(stats.get("role_counts") or {})
            role_counts[body.role] = int(role_counts.get(body.role, 0)) + 1
            stats.update({
                "last_active_at": utcnow().isoformat(),
                "role_counts": role_counts,
                "total_text_turns": int(stats.get("total_text_turns", 0)) + (0 if body.voice_call else 1),
                "total_voice_call_turns": int(stats.get("total_voice_call_turns", 0)) + (1 if body.voice_call else 0),
                "voice_date": today,
                "today_voice_turns": used,
                "warmth_degree": _lounge_warmth(msg_index),
            })
            _save_pass_stats(db, pcode, stats)
            db.commit()
        except Exception:
            db.rollback()
            log.warning("通行碼封測統計寫入失敗", exc_info=True)

    memory_updated = False
    memory_teaser = ""
    memory_snapshot = None
    if mem is not None:
        memory_updated, memory_teaser = memory_engine.quick_memory_hint(db, mem, message, msg_index)
        memory_snapshot = memory_engine.serialize_memory(mem, body.role)
        if msg_index in (3, 5) or (msg_index >= 3 and msg_index % 3 == 0) or memory_updated:
            background_tasks.add_task(
                memory_engine.extract_and_merge_memory_sync,
                vid or pcode,
                body.role,
                pcode,
                history_payload,
                message,
                reply,
            )

    return {
        "reply": reply,
        "role": body.role,
        "message_index": msg_index,
        "free_limit": limit,
        "remaining_free": None if unlocked_by_pass else max(0, limit - msg_index),
        "unlocked_by_pass": unlocked_by_pass,
        "audio_url": audio_url,
        "paywall_required": False,
        "voice_quota_exhausted": pass_voice_quota_exhausted,
        "voice_quota_notice": PASS_VOICE_QUOTA_NOTICE if pass_voice_quota_exhausted else "",
        "memory_updated": memory_updated,
        "memory_teaser": memory_teaser,
        "memory_snapshot": memory_snapshot,
    }


@app.get("/api/v1/lounge/audio/{clip_id}")
def get_lounge_audio(clip_id: str, expires: int, signature: str):
    if not clip_id.isalnum() or not verify_signed(f"lounge_audio:{clip_id}:{expires}", expires, signature):
        raise HTTPException(403, "語音連結已失效")
    path = AUDIO_DIR / f"lounge-{clip_id}.mp3"
    if not path.is_file():
        raise HTTPException(404, "找不到語音檔")
    return FileResponse(
        path,
        media_type="audio/mpeg",
        filename=f"glimmer-lounge-{clip_id}.mp3",
        content_disposition_type="inline",
        headers={"Cache-Control": "private, max-age=3600"},
    )


# --- 限流 AI 文字客服小幫手 -------------------------------------------------


class SupportChatRequest(BaseModel):
    message: str
    history: list[ChatTurn] = []


@app.post("/api/v1/support/chat")
def support_chat_endpoint(body: SupportChatRequest, request: Request, db: Session = Depends(get_db)):
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "請輸入您想詢問的問題")
    if len(message) > 300:
        raise HTTPException(400, "問題請控制在 300 字以內")

    ip = client_ip(request)
    limit = settings.support_chat_per_ip_per_day
    ip_hash, usage_date, used = consume_ip_daily_quota(
        db,
        "support",
        ip,
        limit,
        status_code=429,
        detail=f"今日客服小幫手提問次數已達上限（每日 {limit} 則），如需專人協助請來信 t0927002793@gmail.com",
    )
    try:
        reply = ai.support_chat(message, [{"role": t.role, "content": t.content} for t in body.history[-6:]])
    except Exception:
        refund_ip_daily_quota(db, ip_hash, usage_date)
        raise
    return {
        "reply": reply,
        "remaining_today": max(0, limit - used),
        "daily_limit": limit,
    }


# --- 試營運早鳥半價候補名單（NT$99 首發解鎖碼，限額 50 名） ----------------


class WaitlistBody(BaseModel):
    contact: str = Field(min_length=3, max_length=160)
    order_no: str | None = Field(default=None, max_length=32)
    plan_code: str | None = Field(default=None, max_length=20)


WAITLIST_IP_MAX = 3
WAITLIST_QUOTA = 50


@app.post("/api/v1/waitlist")
def join_waitlist(body: WaitlistBody, request: Request, db: Session = Depends(get_db)):
    contact = body.contact.strip()
    if len(contact) < 3:
        raise HTTPException(400, "請輸入有效的 Email 或 IG／Threads 帳號")
    ip_hash = sha256_hex(client_ip(request))

    existing = db.scalar(
        select(EarlyBirdWaitlist).where(func.lower(EarlyBirdWaitlist.contact) == contact.lower())
    )
    total = int(db.scalar(select(func.count(EarlyBirdWaitlist.id))) or 0)
    if existing:
        return {
            "ok": True,
            "already_registered": True,
            "message": "這個帳號已在早鳥候補名單中，金流開通第一時間會寄送 NT$99 首發半價解鎖碼給您！",
            "total_count": total,
            "remaining_spots": max(0, WAITLIST_QUOTA - total),
        }

    ip_count = int(
        db.scalar(select(func.count(EarlyBirdWaitlist.id)).where(EarlyBirdWaitlist.ip_hash == ip_hash)) or 0
    )
    if ip_count >= WAITLIST_IP_MAX:
        raise HTTPException(429, "同一裝置最多可登記 3 筆早鳥名額，您的卡位已保留，請靜候開通通知。")

    entry = EarlyBirdWaitlist(
        contact=contact,
        order_no=(body.order_no or "").strip()[:32] or None,
        plan_code=(body.plan_code or "").strip()[:20] or None,
        ip_hash=ip_hash,
        created_at=utcnow(),
    )
    db.add(entry)
    db.commit()
    total += 1
    return {
        "ok": True,
        "already_registered": False,
        "message": "卡位成功！金流開通第一時間將寄送『NT$99 首發半價解鎖碼』給您。",
        "total_count": total,
        "remaining_spots": max(0, WAITLIST_QUOTA - total),
    }


@app.get("/api/v1/admin/waitlist", dependencies=[Depends(require_admin)])
def admin_waitlist(db: Session = Depends(get_db)):
    rows = db.scalars(select(EarlyBirdWaitlist).order_by(EarlyBirdWaitlist.id.desc())).all()
    return {
        "total": len(rows),
        "limit": WAITLIST_QUOTA,
        "items": [
            {
                "id": r.id,
                "contact": r.contact,
                "order_no": r.order_no,
                "plan_code": r.plan_code,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@app.get("/api/v1/admin/waitlist/export.csv", dependencies=[Depends(require_admin)])
def admin_waitlist_export_csv(db: Session = Depends(get_db)):
    now = utcnow().astimezone(TAIPEI)
    rows = db.scalars(select(EarlyBirdWaitlist).order_by(EarlyBirdWaitlist.id.asc())).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["編號", "聯絡方式(Email/IG/Threads)", "訂單編號", "方案", "登記時間(台灣時間)"])
    for r in rows:
        created_tw = r.created_at.astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M:%S")
        writer.writerow([r.id, r.contact, r.order_no or "", r.plan_code or "", created_tw])
    filename = f"glimmer-waitlist-{now:%Y%m%d}.csv"
    return Response(
        content=("﻿" + buf.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/v1/lounge/tts-stream")
async def lounge_tts_stream(token: str):
    """低延遲 HTTP 音訊串流端點（ElevenLabs Flash v2.5 stream，收到首塊立刻送往手機播放）。"""
    with _tts_stream_lock:
        entry = _tts_stream_tokens.pop(token, None)
    if entry is None:
        raise HTTPException(404, "語音串流連結已失效或已使用")
    created_at, script, voice_id, model_id = entry
    if time.monotonic() - created_at > 120.0:
        raise HTTPException(403, "語音串流連結已逾時")
    return StreamingResponse(
        ai.elevenlabs_tts_stream_http(script, voice_id=voice_id, model_id=model_id),
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.get("/api/v1/lounge/filler/{role}/{idx}")
def lounge_filler_clip(role: Literal["bartender", "listener", "crush_sim"], idx: int):
    """0.3~0.5 秒自然過渡墊詞語音（與線上鎖定女聲／男聲同一 Voice ID，合成一次後永久磁碟快取）。"""
    phrases = ai.CALL_FILLER_PHRASES.get(role) or ai.CALL_FILLER_PHRASES["listener"]
    if idx < 0 or idx >= len(phrases):
        raise HTTPException(404, "無此墊詞編號")
    spec = ai.LOUNGE_ROLES[role]
    voice_id = ai._resolve_elevenlabs_voice_id(voice=spec["voice"], gender=spec.get("gender"), role=role)
    filler_dir = AUDIO_DIR / "fillers"
    filler_dir.mkdir(parents=True, exist_ok=True)
    clip_path = filler_dir / f"{voice_id}_{idx}.mp3"
    if not (clip_path.is_file() and clip_path.stat().st_size > 0):
        with _tts_lock:
            if not (clip_path.is_file() and clip_path.stat().st_size > 0):
                model_id = settings.elevenlabs_voice_call_model_id or "eleven_flash_v2_5"
                audio_bytes = ai.synthesize_speech(
                    phrases[idx],
                    voice=spec["voice"],
                    gender=spec.get("gender"),
                    role=role,
                    model_id=model_id,
                )
                tmp = clip_path.with_suffix(".part")
                tmp.write_bytes(audio_bytes)
                tmp.replace(clip_path)
    return FileResponse(
        clip_path,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


def _ws_client_ip(ws: WebSocket) -> str:
    return extract_client_ip(ws.headers, ws.client.host if ws.client else None)


def _ws_precheck_turn(
    *,
    ip: str,
    anon_id: str | None = None,
    role: str,
    pass_code: str,
    strict_pass: bool = True,
    visitor_id: str,
    history: list[dict[str, str]],
    cached_memory: dict | None = None,
) -> dict:
    db = SessionLocal()
    try:
        unlocked_by_pass = False
        msg_index = len([t for t in history if t.get("role") == "user"]) + 1
        pcode = ""
        remaining_free: int | None = None
        if pass_code.strip():
            if strict_pass:
                active = verify_active_pass(db, pass_code)
                unlocked_by_pass = True
                pcode = active.code
            else:
                try:
                    active = verify_active_pass(db, pass_code)
                    unlocked_by_pass = True
                    pcode = active.code
                except HTTPException:
                    pass
        voice_call_allowed = True
        voice_quota_exhausted = False
        if unlocked_by_pass:
            paid_used = get_ip_daily_count(db, "lounge_call_paid", ip)
            if paid_used < 30:
                consume_ip_daily_quota(db, "lounge_call_paid", ip, 30, status_code=429, detail="今日語音通話次數已達上限")
            if pcode:
                stats = _pass_stats(db, pcode)
                if _today_voice_turns(stats) >= PASS_VOICE_DAILY_LIMIT:
                    voice_quota_exhausted = True
                    voice_call_allowed = False
        else:
            # 先驗 2 句免費語音上限，再扣文字試聊額度；若文字額度已滿則退還語音額度，嚴禁 402 誤扣
            free_call_detail = {
                "message": "免費語音通話體驗已達 2 句上限，升級 NT$599 七日數位陪伴通行證即可每日暢享深夜語音電話！",
                "paywall_required": True,
                "free_limit": 2,
                "used_count": 2,
            }
            voice_free_keys, _ = consume_dual_daily_quota(
                db, "lounge_call_free", ip, anon_id, 2, status_code=402, detail=free_call_detail
            )
            limit = settings.lounge_free_messages_per_ip_per_day
            paywall_detail = {
                "message": f"今日 {limit} 句免費試聊已用完，升級 NT$599 七日數位陪伴通行證即可無限暢聊微醺包廂！",
                "paywall_required": True,
                "free_limit": limit,
                "used_count": limit,
            }
            try:
                _, msg_index = consume_dual_daily_quota(
                    db, "lounge", ip, anon_id, limit, status_code=402, detail=paywall_detail
                )
            except HTTPException:
                refund_dual_daily_quota(db, voice_free_keys)
                raise
            remaining_free = max(0, limit - msg_index)

        vid = visitor_id.strip()[:80]
        mem_key = f"{vid}|{pcode}|{role}"
        if cached_memory is not None and mem_key in cached_memory:
            # 接通時已預載熟客記憶，首句不必再查一次 DB；用過即丟，後續回合重新讀取最新記憶
            mem_ctx = cached_memory.pop(mem_key)
        else:
            mem = (
                memory_engine.get_or_create_memory(db, visitor_id=vid or pcode, role=role, pass_code=pcode)
                if (vid or pcode)
                else None
            )
            mem_ctx = memory_engine.format_memory_for_prompt(mem) if mem is not None else ""
            if cached_memory is not None:
                cached_memory[mem_key] = mem_ctx
        return {
            "unlocked_by_pass": unlocked_by_pass,
            "pcode": pcode,
            "vid": vid,
            "msg_index": msg_index,
            "remaining_free": remaining_free,
            "voice_call_allowed": voice_call_allowed,
            "voice_quota_exhausted": voice_quota_exhausted,
            "mem_ctx": mem_ctx,
        }
    finally:
        db.close()


def _ws_post_turn_bg(
    *,
    role: str,
    pcode: str,
    vid: str,
    unlocked_by_pass: bool,
    voice_call_allowed: bool,
    msg_index: int,
    history: list[dict[str, str]],
    message: str,
    reply: str,
) -> tuple[bool, str, dict | None]:
    db = SessionLocal()
    try:
        if unlocked_by_pass and pcode:
            try:
                stats = _pass_stats(db, pcode)
                today = _taipei_today()
                used = _today_voice_turns(stats) + (1 if voice_call_allowed else 0)
                role_counts = dict(stats.get("role_counts") or {})
                role_counts[role] = int(role_counts.get(role, 0)) + 1
                stats.update({
                    "last_active_at": utcnow().isoformat(),
                    "role_counts": role_counts,
                    "total_voice_call_turns": int(stats.get("total_voice_call_turns", 0)) + 1,
                    "voice_date": today,
                    "today_voice_turns": used,
                    "warmth_degree": _lounge_warmth(msg_index),
                })
                _save_pass_stats(db, pcode, stats)
                db.commit()
            except Exception:
                db.rollback()
                log.warning("WS 通行碼統計寫入失敗", exc_info=True)

        memory_updated = False
        memory_teaser = ""
        memory_snapshot = None
        if vid or pcode:
            mem = memory_engine.get_or_create_memory(db, visitor_id=vid or pcode, role=role, pass_code=pcode)
            memory_updated, memory_teaser = memory_engine.quick_memory_hint(db, mem, message, msg_index)
            memory_snapshot = memory_engine.serialize_memory(mem, role)
        return memory_updated, memory_teaser, memory_snapshot
    finally:
        db.close()


def _ws_prewarm_db(*, pass_code: str, visitor_id: str, roles: list[str], cache: dict[str, str]) -> None:
    """通話接通時預熱 DB 連線並預載熟客記憶（只讀，不扣任何額度）。"""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        pcode = ""
        if pass_code.strip():
            try:
                pcode = verify_active_pass(db, pass_code).code
            except HTTPException:
                pcode = ""
        vid = (visitor_id or "").strip()[:80]
        if not (vid or pcode):
            return
        for role in roles:
            try:
                mem = memory_engine.get_or_create_memory(db, visitor_id=vid or pcode, role=role, pass_code=pcode)
                cache[f"{vid}|{pcode}|{role}"] = memory_engine.format_memory_for_prompt(mem) if mem is not None else ""
            except Exception:
                db.rollback()
    except Exception:
        log.info("WS 預熱 DB 略過", exc_info=True)
    finally:
        db.close()


@app.websocket("/api/v1/lounge/ws-call")
async def lounge_ws_call(ws: WebSocket):
    """
    全雙工即時語音通話 WebSocket：
    Frontend <-> FastAPI WS <-> ElevenLabs Flash v2.5 WS (pcm_24000)
    支援預熱連線、4~6 字首包即送 TTS、<0.1s Barge-in cancel 與 100% 背景記憶萃取。
    """
    await ws.accept()
    ip = _ws_client_ip(ws)
    ws_anon_id = verify_anon_cookie_value(ws.cookies.get(ANON_COOKIE))
    ws_fallback_pass, ws_fallback_explicit = _extract_pass_code("", ws)
    active_task: asyncio.Task | None = None
    active_cancel: asyncio.Event | None = None

    # 接通瞬間背景預熱：DB 連線＋熟客記憶預載、LLM 連線池、ElevenLabs HTTP 與 WS 預連線。
    # 使用者講第一句的 1～3 秒內完成，首句不再付冷連線成本。
    warm_visitor = (ws.query_params.get("visitor_id") or "").strip()[:80]
    warm_role = (ws.query_params.get("role") or "").strip()
    warm_memory: dict[str, str] = {}
    el_pool = ai.ElevenLabsWarmPool()
    warm_tasks: list[asyncio.Task] = []

    def _warm_voices_for(role: str) -> list[str]:
        if role in ai.LOUNGE_ROLES:
            spec = ai.LOUNGE_ROLES[role]
            return [ai._resolve_elevenlabs_voice_id(voice=spec["voice"], gender=spec.get("gender"), role=role)]
        return list(dict.fromkeys([settings.voice_id_female, settings.voice_id_male]))

    def _start_prewarm(role: str, visitor_id: str) -> None:
        model_id = (settings.elevenlabs_voice_call_model_id or "eleven_flash_v2_5").strip()
        warm_tasks.append(asyncio.create_task(asyncio.to_thread(
            _ws_prewarm_db, pass_code=ws_fallback_pass, visitor_id=visitor_id, roles=[role] if role in ai.LOUNGE_ROLES else list(ai.LOUNGE_ROLES), cache=warm_memory
        )))
        warm_tasks.append(asyncio.create_task(ai.warm_llm_connection()))
        warm_tasks.append(asyncio.create_task(ai.warm_elevenlabs_http()))
        for vid_ in _warm_voices_for(role):
            el_pool.start_prewarm(vid_, model_id)

    _start_prewarm(warm_role, warm_visitor)

    async def _cancel_active() -> None:
        nonlocal active_task, active_cancel
        if active_cancel is not None:
            active_cancel.set()
        if active_task is not None and not active_task.done():
            active_task.cancel()
            try:
                await active_task
            except (asyncio.CancelledError, Exception):
                pass
        active_task = None
        active_cancel = None

    async def _run_turn(turn_id: str, payload: dict, cancel_ev: asyncio.Event) -> None:
        role = str(payload.get("role") or "listener")
        if role not in ai.LOUNGE_ROLES:
            await ws.send_json({"type": "error", "turn_id": turn_id, "status": 400, "message": "不支援的駐店角色"})
            return
        message = str(payload.get("message") or "").strip()[:500]
        if not message:
            await ws.send_json({"type": "error", "turn_id": turn_id, "status": 400, "message": "請輸入想說的話"})
            return
        raw_history = payload.get("history") or []
        history = [
            {"role": str(t.get("role", "")), "content": str(t.get("content", ""))}
            for t in raw_history[-10:]
            if isinstance(t, dict)
        ]
        explicit_pass = str(payload.get("pass_code") or "").strip().upper()[:40]
        pass_code = explicit_pass or ws_fallback_pass
        strict_pass = bool(explicit_pass) or (bool(ws_fallback_pass) and ws_fallback_explicit)
        visitor_id = str(payload.get("visitor_id") or "")
        target_sample = str(payload.get("target_sample") or "").strip()

        try:
            ctx = await asyncio.to_thread(
                _ws_precheck_turn,
                ip=ip,
                anon_id=ws_anon_id,
                role=role,
                pass_code=pass_code,
                strict_pass=strict_pass,
                visitor_id=visitor_id,
                history=history,
                cached_memory=warm_memory,
            )
        except HTTPException as exc:
            detail = exc.detail
            msg = detail.get("message") if isinstance(detail, dict) else str(detail)
            await ws.send_json({
                "type": "error",
                "turn_id": turn_id,
                "status": exc.status_code,
                "paywall_required": exc.status_code == 402,
                "message": msg,
            })
            return

        role_spec = ai.LOUNGE_ROLES[role]
        voice_id = ai._resolve_elevenlabs_voice_id(
            voice=role_spec["voice"], gender=role_spec.get("gender"), role=role
        )
        throttled, _ = elevenlabs_quota.should_throttle_lounge_tts(visitor_key=ip, non_blocking=True)
        can_stream_audio = ctx["voice_call_allowed"] and not throttled

        async def _send_text(delta: str) -> None:
            if not cancel_ev.is_set():
                await ws.send_json({"type": "text_delta", "turn_id": turn_id, "delta": delta})

        async def _send_audio(b64_pcm: str) -> None:
            if not cancel_ev.is_set():
                await ws.send_json({
                    "type": "audio_chunk",
                    "turn_id": turn_id,
                    "audio": b64_pcm,
                    "sample_rate": 24000,
                })

        try:
            if can_stream_audio:
                reply, llm_ms, ttfa_ms = await ai.stream_llm_to_elevenlabs_ws(
                    role=role,
                    message=message,
                    history=history,
                    target_sample=target_sample,
                    memory_context=ctx["mem_ctx"],
                    voice_id=voice_id,
                    cancel_event=cancel_ev,
                    el_ws_pool=el_pool,
                    on_text_delta=_send_text,
                    on_audio_chunk=_send_audio,
                )
            else:
                parts: list[str] = []
                t0 = time.perf_counter()
                llm_ms = None
                async for delta in ai.lounge_chat_stream(
                    role, message, history, target_sample=target_sample, memory_context=ctx["mem_ctx"], voice_call=True
                ):
                    if cancel_ev.is_set():
                        return
                    if llm_ms is None:
                        llm_ms = round((time.perf_counter() - t0) * 1000)
                    parts.append(delta)
                    await _send_text(delta)
                reply = "".join(parts).strip()
                ttfa_ms = None
        except asyncio.CancelledError:
            return
        except Exception as exc:
            log.warning("WS 語音回合失敗：%s", type(exc).__name__)
            if not cancel_ev.is_set():
                await ws.send_json({
                    "type": "error",
                    "turn_id": turn_id,
                    "status": 502,
                    "message": "通話連線稍微分神了，再講一次試試看",
                })
            return

        if cancel_ev.is_set():
            return

        # 先立刻通知前端回合完成（0ms 等待 DB 記憶萃取）
        await ws.send_json({
            "type": "turn_done",
            "turn_id": turn_id,
            "reply": reply,
            "llm_first_token_ms": llm_ms,
            "ttfa_ms": ttfa_ms,
            "remaining_free": ctx["remaining_free"],
            "voice_quota_exhausted": ctx["voice_quota_exhausted"],
            "voice_quota_notice": PASS_VOICE_QUOTA_NOTICE if ctx["voice_quota_exhausted"] else "",
            "preset_audio_url": (
                elevenlabs_quota.pick_lounge_preset(role, seed_text=f"{ip}:{reply}")
                if (ctx["voice_call_allowed"] and throttled)
                else None
            ),
        })

        # 100% 背景非同步更新統計與記憶萃取
        async def _bg_memory() -> None:
            try:
                mem_upd, mem_teaser, mem_snap = await asyncio.to_thread(
                    _ws_post_turn_bg,
                    role=role,
                    pcode=ctx["pcode"],
                    vid=ctx["vid"],
                    unlocked_by_pass=ctx["unlocked_by_pass"],
                    voice_call_allowed=ctx["voice_call_allowed"],
                    msg_index=ctx["msg_index"],
                    history=history,
                    message=message,
                    reply=reply,
                )
                if mem_upd and mem_snap:
                    try:
                        await ws.send_json({
                            "type": "memory_update",
                            "memory_updated": mem_upd,
                            "memory_teaser": mem_teaser,
                            "memory_snapshot": mem_snap,
                        })
                    except Exception:
                        pass
                if (ctx["vid"] or ctx["pcode"]) and (
                    ctx["msg_index"] in (3, 5)
                    or (ctx["msg_index"] >= 3 and ctx["msg_index"] % 3 == 0)
                    or mem_upd
                ):
                    await asyncio.to_thread(
                        memory_engine.extract_and_merge_memory_sync,
                        ctx["vid"] or ctx["pcode"],
                        role,
                        ctx["pcode"],
                        history,
                        message,
                        reply,
                    )
            except Exception:
                log.warning("WS 背景記憶更新略過", exc_info=True)

        asyncio.create_task(_bg_memory())

    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except Exception:
                continue
            msg_type = data.get("type")
            if msg_type == "ping":
                await ws.send_json({"type": "pong"})
            elif msg_type == "cancel":
                await _cancel_active()
                await ws.send_json({"type": "cancelled"})
            elif msg_type == "hello":
                # 前端接通後立刻告知角色與訪客，補做該角色的記憶預載與音色預連線
                h_role = str(data.get("role") or "").strip()
                h_vid = str(data.get("visitor_id") or "").strip()[:80]
                if (h_role and h_role != warm_role) or (h_vid and h_vid != warm_visitor):
                    _start_prewarm(h_role or warm_role, h_vid or warm_visitor)
            elif msg_type == "turn":
                await _cancel_active()
                turn_id = str(data.get("turn_id") or secrets.token_hex(6))
                active_cancel = asyncio.Event()
                active_task = asyncio.create_task(_run_turn(turn_id, data, active_cancel))
    except WebSocketDisconnect:
        await _cancel_active()
    except Exception:
        await _cancel_active()
    finally:
        for t in warm_tasks:
            if not t.done():
                t.cancel()
        try:
            await el_pool.aclose()
        except Exception:
            pass


class AdminVoiceAuditionRequest(BaseModel):
    action: Literal["list_voices", "search_shared", "add_shared", "synthesize"]
    voice_id: str = ""
    public_owner_id: str = ""
    name: str = ""
    text: str = ""
    model_id: str = "eleven_flash_v2_5"
    accent: str = "taiwanese"
    search: str = ""
    use_cases: str = ""


@app.post("/api/v1/admin/voice-audition", dependencies=[Depends(require_admin)])
def admin_voice_audition(body: AdminVoiceAuditionRequest):
    """管理員專用 ElevenLabs 音色篩選與試聽合成工具（絕不回傳 API 金鑰）。"""
    api_key = settings.elevenlabs_api_key.strip()
    if not api_key:
        raise HTTPException(503, "ELEVENLABS_API_KEY 尚未設定")
    hc = ai._get_el_http_client()
    headers = {"xi-api-key": api_key}

    if body.action == "list_voices":
        sub = hc.get("https://api.elevenlabs.io/v1/user/subscription", headers=headers).json()
        vs = hc.get("https://api.elevenlabs.io/v1/voices", headers=headers).json().get("voices", [])
        return {
            "tier": sub.get("tier"),
            "character_count": sub.get("character_count"),
            "character_limit": sub.get("character_limit"),
            "voice_slots_used": sub.get("voice_slots_used"),
            "voice_limit": sub.get("voice_limit"),
            "voices": [
                {
                    "voice_id": v.get("voice_id"),
                    "name": v.get("name"),
                    "category": v.get("category"),
                    "labels": v.get("labels"),
                }
                for v in vs
                if v.get("category") != "premade"
            ],
        }

    if body.action == "search_shared":
        params: dict[str, object] = {"language": "zh", "gender": "female", "page_size": 30}
        if body.accent:
            params["accent"] = body.accent
        if body.search:
            params["search"] = body.search
        if body.use_cases:
            params["use_cases"] = body.use_cases
        r = hc.get("https://api.elevenlabs.io/v1/shared-voices", headers=headers, params=params)
        data = r.json()
        return {
            "status": r.status_code,
            "voices": [
                {
                    "voice_id": v.get("voice_id"),
                    "public_owner_id": v.get("public_owner_id"),
                    "name": v.get("name"),
                    "accent": v.get("accent"),
                    "age": v.get("age"),
                    "use_case": v.get("use_case"),
                    "description": (v.get("description") or "")[:160],
                }
                for v in data.get("voices", [])
            ],
        }

    if body.action == "add_shared":
        if not body.public_owner_id or not body.voice_id:
            raise HTTPException(400, "缺少 public_owner_id 或 voice_id")
        r = hc.post(
            f"https://api.elevenlabs.io/v1/voices/add/{body.public_owner_id}/{body.voice_id}",
            headers={**headers, "Content-Type": "application/json"},
            json={"new_name": body.name or body.voice_id},
        )
        return {"status": r.status_code, "body": r.json() if r.content else {}}

    if body.action == "synthesize":
        if not body.voice_id or not body.text.strip():
            raise HTTPException(400, "缺少 voice_id 或 text")
        t0 = time.perf_counter()
        url = (
            f"https://api.elevenlabs.io/v1/text-to-speech/{body.voice_id}/stream"
            f"?optimize_streaming_latency=4&output_format=mp3_44100_128"
        )
        payload = {
            "text": body.text.strip(),
            "model_id": body.model_id,
            "voice_settings": ai._voice_call_tts_settings(body.model_id),
        }
        chunks: list[bytes] = []
        ttfb_ms = None
        with hc.stream("POST", url, headers={**headers, "Accept": "audio/mpeg"}, json=payload) as resp:
            if resp.status_code >= 400:
                raise HTTPException(502, f"ElevenLabs HTTP {resp.status_code}: {resp.read().decode('utf-8', 'ignore')[:200]}")
            for ch in resp.iter_bytes(chunk_size=4096):
                if ch:
                    if ttfb_ms is None:
                        ttfb_ms = round((time.perf_counter() - t0) * 1000)
                    chunks.append(ch)
        total_ms = round((time.perf_counter() - t0) * 1000)
        raw_mp3 = b"".join(chunks)
        return {
            "voice_id": body.voice_id,
            "model_id": body.model_id,
            "ttfb_ms": ttfb_ms,
            "total_ms": total_ms,
            "bytes": len(raw_mp3),
            "mp3_base64": base64.b64encode(raw_mp3).decode("ascii"),
        }
    raise HTTPException(400, "不支援的 action")
