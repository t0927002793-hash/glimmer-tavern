"""身分、簽章、限流與上傳檢查。"""

import hashlib
import hmac
import io
import secrets
import threading
import time
from collections import defaultdict, deque

import httpx
from fastapi import Depends, Header, HTTPException, Request, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from .config import settings
from .db import Order, get_db

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
ADMIN_COOKIE = "glimmer_admin"
ADMIN_TTL = 12 * 3600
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


def signed_audio_url(order_no: str) -> str:
    expires = int(time.time()) + AUDIO_URL_TTL
    return f"/api/v1/orders/{order_no}/audio?expires={expires}&signature={sign(f'audio:{order_no}:{expires}')}"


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


def client_ip(request: Request) -> str:
    # Render 前方的 Cloudflare 會覆寫此標頭；X-Forwarded-For 則可被用戶端偽造來繞過限流。
    # 其他環境不經 Cloudflare，不可信任此標頭。
    if settings.on_render and (ip := request.headers.get("cf-connecting-ip")):
        return ip
    return request.client.host if request.client else "unknown"


# --- 上傳與 LINE 身分 -------------------------------------------------------


def read_image(upload: UploadFile) -> tuple[bytes, str]:
    """讀取上傳檔並回傳 (內容, MIME)。"""
    content = upload.file.read(MAX_IMAGE_BYTES + 1)
    return content, inspect_image(content)


def inspect_image(content: bytes) -> str:
    """回傳 MIME；以實際檔案內容判斷格式，不信任副檔名與 Content-Type。"""
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "單張圖片不可超過 5MB")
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
