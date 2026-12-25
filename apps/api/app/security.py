"""身分、簽章、限流與上傳檢查。"""

import hashlib
import hmac
import io
import ipaddress
import secrets
import threading
import time
from collections import defaultdict, deque

import httpx
from fastapi import Depends, Header, HTTPException, Request, Response, UploadFile
from zoneinfo import ZoneInfo

from PIL import Image
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import IpDailyUsage, Order, get_db, utcnow

_TAIPEI = ZoneInfo("Asia/Taipei")

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
ADMIN_COOKIE = "glimmer_admin"
ADMIN_TTL = 12 * 3600
ANON_COOKIE = "glimmer_anon_id"
ANON_TTL = 365 * 24 * 3600
AUDIO_URL_TTL = 6 * 3600
_decode_lock = threading.Lock()


def sha256_hex(value: bytes | str) -> str:
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def sign(message: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), message.encode(), hashlib.sha256).hexdigest()


def verify_signed(message: str, expires: int, signature: str) -> bool:
    return expires >= time.time() and hmac.compare_digest(sign(message).encode(), signature.encode())


# --- 訂單存取 -------------------------------------------------------------


def authorized_order(db: Session, order_no: str, token: str | None) -> Order:
    order = db.get(Order, order_no)
    if order is None or not token or not hmac.compare_digest(order.access_token_hash, sha256_hex(token)):
        # 不區分「不存在」與「權杖錯誤」，避免被用來枚舉訂單
        raise HTTPException(404, "找不到訂單，或您沒有檢視權限")
    return order


def current_order(
    order_no: str, x_access_token: str | None = Header(default=None), db: Session = Depends(get_db)
) -> Order:
    return authorized_order(db, order_no, x_access_token)


def signed_audio_url(order_no: str, voice: str = "") -> str:
    expires = int(time.time()) + AUDIO_URL_TTL
    if voice in ("male", "female"):
        signature = sign(f"audio:{order_no}:{expires}:{voice}")
        return f"/api/v1/orders/{order_no}/audio?expires={expires}&signature={signature}&voice={voice}"
    return f"/api/v1/orders/{order_no}/audio?expires={expires}&signature={sign(f'audio:{order_no}:{expires}')}"


def signed_lounge_audio_url(clip_id: str) -> str:
    expires = int(time.time()) + AUDIO_URL_TTL
    return f"/api/v1/lounge/audio/{clip_id}?expires={expires}&signature={sign(f'lounge_audio:{clip_id}:{expires}')}"


# --- 管理員 ---------------------------------------------------------------


def create_admin_session() -> str:
    expires = int(time.time()) + ADMIN_TTL
    nonce = secrets.token_hex(8)
    return f"{expires}.{nonce}.{sign(f'admin:{expires}.{nonce}:{sha256_hex(settings.admin_password)}')}"


def require_admin(request: Request) -> None:
    parts = request.cookies.get(ADMIN_COOKIE, "").split(".")
    if settings.admin_password and len(parts) == 3 and parts[0].isdigit():
        expires, nonce, signature = parts
        # 簽章綁定密碼雜湊：更換 ADMIN_PASSWORD 後舊工作階段立即失效
        message = f"admin:{expires}.{nonce}:{sha256_hex(settings.admin_password)}"
        if verify_signed(message, int(expires), signature):
            return
    raise HTTPException(401, "請先登入管理後台")


# --- 限流（單一 worker 記憶體滑動視窗） -------------------------------------


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int, message: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                raise HTTPException(429, message)
            hits.append(now)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def _normalize_ip(raw: str | None) -> str:
    s = (raw or "").strip()
    if s.startswith("::ffff:"):
        s = s[7:]
    return s


def _is_loopback_ip(raw: str | None) -> bool:
    clean = _normalize_ip(raw)
    if not clean:
        return False
    if clean in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        return ipaddress.ip_address(clean).is_loopback
    except ValueError:
        return False


# Cloudflare 官方代理網段（IPv4 & IPv6），避免從 X-Forwarded-For 誤抓 Cloudflare 邊緣共用 IP
_CLOUDFLARE_NETWORKS: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = tuple(
    ipaddress.ip_network(cidr, strict=False)
    for cidr in (
        "173.245.48.0/20",
        "103.21.244.0/22",
        "103.22.200.0/22",
        "103.31.4.0/22",
        "141.101.64.0/18",
        "108.162.192.0/18",
        "190.93.240.0/20",
        "188.114.96.0/20",
        "197.234.240.0/22",
        "198.41.128.0/17",
        "162.158.0.0/15",
        "104.16.0.0/13",
        "104.24.0.0/14",
        "172.64.0.0/13",
        "131.0.72.0/22",
        "2400:cb00::/32",
        "2606:4700::/32",
        "2803:f800::/32",
        "2405:b500::/32",
        "2405:8100::/32",
        "2a06:98c0::/29",
        "2c0f:f248::/32",
    )
)


def _is_private_or_internal_ip(raw: str | None) -> bool:
    clean = _normalize_ip(raw)
    if not clean:
        return True
    try:
        addr = ipaddress.ip_address(clean)
        return addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved
    except ValueError:
        return True


def is_cloudflare_ip(raw: str | None) -> bool:
    clean = _normalize_ip(raw)
    if not clean:
        return False
    try:
        addr = ipaddress.ip_address(clean)
    except ValueError:
        return False
    return any(addr in net for net in _CLOUDFLARE_NETWORKS)


def _is_usable_client_ip(raw: str | None) -> bool:
    return not _is_private_or_internal_ip(raw) and not is_cloudflare_ip(raw)


def extract_client_ip_with_meta(headers, client_host: str | None) -> tuple[str, str]:
    """HTTP 與 WebSocket 共用的防偽造客戶端 IP 解析（同時回傳來源標籤供日誌稽核）。
    - 非 Render 環境一律不信任代理標頭（防止 X-Forwarded-For 偽造）。
    - Render 環境解析順序：
      1. 本機 render-proxy.mjs 覆寫的 x-glimmer-real-ip（僅限 loopback 來路且非內網／非 Cloudflare）
      2. Cloudflare cf-connecting-ip（有效公網且非 Cloudflare 代理段）
      3. true-client-ip / x-render-client-ip（有效公網且非 Cloudflare 代理段）
      4. X-Forwarded-For 由右往左掃描，跳過內網 IP 與 Cloudflare 代理段，取最右側真實用戶 IP
      5. 退路：X-Forwarded-For 最右側非內網 IP → socket remote host
    """
    host = _normalize_ip(client_host)
    if settings.on_render:
        if _is_loopback_ip(host):
            proxy_ip = _normalize_ip(headers.get("x-glimmer-real-ip"))
            if proxy_ip and _is_usable_client_ip(proxy_ip):
                return proxy_ip, "render-proxy"
        for hdr in ("cf-connecting-ip", "true-client-ip", "x-render-client-ip"):
            ip = _normalize_ip(headers.get(hdr))
            if ip and _is_usable_client_ip(ip):
                return ip, hdr
        if xff := headers.get("x-forwarded-for"):
            parts = [_normalize_ip(p) for p in xff.split(",") if _normalize_ip(p)]
            for candidate in reversed(parts):
                if _is_usable_client_ip(candidate):
                    return candidate, "xff-rightmost-non-cf"
            for candidate in reversed(parts):
                if not _is_private_or_internal_ip(candidate):
                    return candidate, "xff-rightmost-fallback"
            if parts:
                return parts[-1], "xff-last"
    return (host or "unknown"), "socket"


def extract_client_ip(headers, client_host: str | None) -> str:
    ip, _ = extract_client_ip_with_meta(headers, client_host)
    return ip


def client_ip(request: Request) -> str:
    return extract_client_ip(request.headers, request.client.host if request.client else None)



def make_anon_cookie_value() -> str:
    anon_id = secrets.token_hex(16)
    sig = sign(f"anon:{anon_id}")[:32]
    return f"{anon_id}.{sig}"


def verify_anon_cookie_value(raw: str | None) -> str | None:
    if not raw or "." not in raw:
        return None
    anon_id, sig = raw.strip().split(".", 1)
    if len(anon_id) < 16 or len(anon_id) > 64 or not anon_id.isalnum():
        return None
    expected = sign(f"anon:{anon_id}")[:32]
    if not hmac.compare_digest(expected.encode(), sig.encode()):
        return None
    return anon_id


def get_or_issue_anon_id(conn) -> tuple[str, str | None]:
    """讀取已簽章的 HttpOnly 匿名裝置 Cookie；若無效或缺少則簽發一組新值。"""
    raw = conn.cookies.get(ANON_COOKIE) if hasattr(conn, "cookies") else None
    verified = verify_anon_cookie_value(raw)
    if verified:
        return verified, None
    new_val = make_anon_cookie_value()
    return new_val.split(".", 1)[0], new_val


def set_anon_cookie(response: Response, cookie_value: str | None, *, secure: bool | None = None) -> None:
    if not cookie_value:
        return
    response.set_cookie(
        key=ANON_COOKIE,
        value=cookie_value,
        max_age=ANON_TTL,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.on_render if secure is None else secure,
    )


def get_ip_daily_count(db: Session, namespace: str, ip: str) -> int:
    ip_hash = sha256_hex(f"{namespace}:{ip}")
    today = utcnow().astimezone(_TAIPEI).date().isoformat()
    existing = db.scalar(
        select(IpDailyUsage.count).where(IpDailyUsage.ip_hash == ip_hash, IpDailyUsage.usage_date == today)
    )
    return int(existing or 0)


def consume_ip_daily_quota(
    db: Session,
    namespace: str,
    ip: str,
    limit: int,
    *,
    status_code: int = 429,
    detail: str | dict = "今日使用次數已達上限",
) -> tuple[str, str, int]:
    """通用資料庫級單一 IP 每日限流，跨 worker 與重啟共享。回傳 (ip_hash, usage_date, new_count)。"""
    ip_hash = sha256_hex(f"{namespace}:{ip}")
    today = utcnow().astimezone(_TAIPEI).date().isoformat()
    if limit <= 0:
        raise HTTPException(status_code, detail)
    for _ in range(3):
        updated = db.execute(
            update(IpDailyUsage)
            .where(
                IpDailyUsage.ip_hash == ip_hash,
                IpDailyUsage.usage_date == today,
                IpDailyUsage.count < limit,
            )
            .values(count=IpDailyUsage.count + 1, updated_at=utcnow())
        ).rowcount
        if updated:
            db.commit()
            current = db.scalar(
                select(IpDailyUsage.count).where(IpDailyUsage.ip_hash == ip_hash, IpDailyUsage.usage_date == today)
            )
            return ip_hash, today, int(current or 1)
        existing = db.scalar(
            select(IpDailyUsage).where(IpDailyUsage.ip_hash == ip_hash, IpDailyUsage.usage_date == today)
        )
        if existing is not None:
            raise HTTPException(status_code, detail)
        try:
            db.add(IpDailyUsage(ip_hash=ip_hash, usage_date=today, count=1, updated_at=utcnow()))
            db.commit()
            return ip_hash, today, 1
        except IntegrityError:
            db.rollback()
    raise HTTPException(status_code, detail)


def refund_ip_daily_quota(db: Session, ip_hash: str, usage_date: str) -> None:
    db.execute(
        update(IpDailyUsage)
        .where(IpDailyUsage.ip_hash == ip_hash, IpDailyUsage.usage_date == usage_date, IpDailyUsage.count > 0)
        .values(count=IpDailyUsage.count - 1, updated_at=utcnow())
    )
    db.commit()


def get_dual_daily_count(db: Session, namespace: str, ip: str, anon_id: str | None = None) -> int:
    ip_cnt = get_ip_daily_count(db, namespace, ip)
    if not anon_id:
        return ip_cnt
    anon_cnt = get_ip_daily_count(db, f"{namespace}_anon", anon_id)
    return max(ip_cnt, anon_cnt)


def consume_dual_daily_quota(
    db: Session,
    namespace: str,
    ip: str,
    anon_id: str | None,
    limit: int,
    *,
    status_code: int = 429,
    detail: str | dict = "今日使用次數已達上限",
) -> tuple[list[tuple[str, str]], int]:
    """同時對受信任 IP 與已簽章 HttpOnly 裝置 Cookie 計次，任一達上限即擋下且不留下半扣殘留。"""
    ip_hash, usage_date, ip_count = consume_ip_daily_quota(
        db, namespace, ip, limit, status_code=status_code, detail=detail
    )
    keys: list[tuple[str, str]] = [(ip_hash, usage_date)]
    effective_count = ip_count
    if anon_id:
        try:
            a_hash, a_date, a_count = consume_ip_daily_quota(
                db, f"{namespace}_anon", anon_id, limit, status_code=status_code, detail=detail
            )
            keys.append((a_hash, a_date))
            effective_count = max(effective_count, a_count)
        except HTTPException:
            refund_ip_daily_quota(db, ip_hash, usage_date)
            raise
    return keys, effective_count


def refund_dual_daily_quota(db: Session, keys: list[tuple[str, str]]) -> None:
    for ip_hash, usage_date in keys:
        refund_ip_daily_quota(db, ip_hash, usage_date)


def consume_free_trial_quota(db: Session, ip: str, limit: int) -> tuple[str, str]:
    """資料庫級單一 IP 每日免費試算限流，跨 worker 與重啟共享。"""
    ip_hash = sha256_hex(f"free_trial:{ip}")
    today = utcnow().astimezone(_TAIPEI).date().isoformat()
    msg = f"今日免費試算次數已達上限（每日 {limit} 次），請明天再試或升級方案"
    if limit <= 0:
        raise HTTPException(429, msg)
    for _ in range(3):
        updated = db.execute(
            update(IpDailyUsage)
            .where(
                IpDailyUsage.ip_hash == ip_hash,
                IpDailyUsage.usage_date == today,
                IpDailyUsage.count < limit,
            )
            .values(count=IpDailyUsage.count + 1, updated_at=utcnow())
        ).rowcount
        if updated:
            db.commit()
            return ip_hash, today
        existing = db.scalar(
            select(IpDailyUsage).where(IpDailyUsage.ip_hash == ip_hash, IpDailyUsage.usage_date == today)
        )
        if existing is not None:
            raise HTTPException(429, msg)
        try:
            db.add(IpDailyUsage(ip_hash=ip_hash, usage_date=today, count=1, updated_at=utcnow()))
            db.commit()
            return ip_hash, today
        except IntegrityError:
            db.rollback()
    raise HTTPException(429, msg)


def refund_free_trial_quota(db: Session, ip_hash: str, usage_date: str) -> None:
    db.execute(
        update(IpDailyUsage)
        .where(IpDailyUsage.ip_hash == ip_hash, IpDailyUsage.usage_date == usage_date, IpDailyUsage.count > 0)
        .values(count=IpDailyUsage.count - 1, updated_at=utcnow())
    )
    db.commit()


# --- 上傳與 LINE 身分 -------------------------------------------------------


def max_image_bytes() -> int:
    return max(1, settings.max_image_upload_mb) * 1024 * 1024


def read_image(upload: UploadFile) -> tuple[bytes, str]:
    """讀取上傳檔並回傳 (內容, MIME)。"""
    content = upload.file.read(max_image_bytes() + 1)
    return content, inspect_image(content)


def inspect_image(content: bytes) -> str:
    """回傳 MIME；以實際檔案內容判斷格式，不信任副檔名與 Content-Type。"""
    if len(content) > max_image_bytes():
        raise HTTPException(413, f"單張圖片不可超過 {settings.max_image_upload_mb}MB")
    try:
        # 解碼大圖需上百 MB；逐一處理，避免同時上傳時撐爆 512MB 的免費主機
        with _decode_lock, Image.open(io.BytesIO(content), formats=list(IMAGE_TYPES)) as image:
            mime = IMAGE_TYPES[image.format or ""]
            too_large = image.width * image.height > MAX_IMAGE_PIXELS
            if not too_large:
                image.load()
    except Exception as exc:
        raise HTTPException(415, "只接受完整的 PNG、JPG 或 WEBP 圖片") from exc
    if too_large:
        raise HTTPException(413, "圖片尺寸過大，請裁切後再上傳")
    return mime


def verify_line_id_token(id_token: str) -> str:
    """向 LINE 驗證 LIFF ID Token，回傳可信的 LINE userId。"""
    if not settings.next_public_liff_id:
        raise HTTPException(400, "尚未啟用 LINE 登入")
    channel_id = settings.next_public_liff_id.split("-")[0]
    try:
        response = httpx.post(
            "https://api.line.me/oauth2/v2.1/verify",
            data={"id_token": id_token, "client_id": channel_id},
            timeout=10,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "LINE 身分驗證暫時無法使用，請稍後再試") from exc
    if response.status_code != 200:
        raise HTTPException(401, "LINE 登入已過期，請重新開啟頁面")
    return response.json()["sub"]
