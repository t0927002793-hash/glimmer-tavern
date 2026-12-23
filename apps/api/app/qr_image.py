"""TWQR 收款碼來源：後台上傳（資料庫）→ 環境變數 → 本機檔案。"""

import base64
import binascii
import io
import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from .config import QR_DIR, settings
from .db import AppSetting
from .security import inspect_image, sha256_hex

log = logging.getLogger("glimmer.qr")

SETTING_KEY = "twqr_image_data_url"
ENDPOINT = "/api/v1/payments/twqr/qr-image"
MAX_SIDE = 1200
MAX_PNG_BYTES = 400 * 1024


@dataclass(frozen=True)
class QrImage:
    source: Literal["database", "environment", "file"]
    version: str
    content: bytes = b""
    mime: str = ""
    redirect_url: str = ""

    @property
    def url(self) -> str:
        # 版本參數讓更換圖片後，瀏覽器不會沿用舊的收款碼
        return f"{ENDPOINT}?v={self.version}"


@lru_cache(maxsize=4)
def _from_value(value: str, source: Literal["database", "environment"]) -> QrImage | None:
    """解析 data URL 或 https 網址；內容無效時回傳 None，由下一順位接手。"""
    value = value.strip()
    version = sha256_hex(value)[:12]
    if value.startswith("https://"):
        return QrImage(source, version, redirect_url=value)
    header, _, payload = value.partition(",")
    if header.startswith("data:image/") and header.endswith(";base64"):
        try:
            content = base64.b64decode("".join(payload.split()), validate=True)
            return QrImage(source, version, content, inspect_image(content))
        except (binascii.Error, HTTPException):
            pass
    log.error("收款碼設定無效（來源：%s），已略過", source)
    return None


def _from_file() -> QrImage | None:
    # 只取檔名，避免設定值造成路徑跳脫
    path = QR_DIR / os.path.basename(settings.twqr_image_filename)
    if not path.is_file():
        return None
    content = path.read_bytes()
    try:
        return QrImage("file", sha256_hex(content)[:12], content, inspect_image(content))
    except HTTPException:
        log.error("收款碼檔案不是有效圖片，已略過")
        return None


def current(db: Session) -> QrImage | None:
    stored = db.get(AppSetting, SETTING_KEY)
    if stored and (image := _from_value(stored.value, "database")):
        return image
    if settings.twqr_image_data_url and (image := _from_value(settings.twqr_image_data_url, "environment")):
        return image
    return _from_file()


def save(db: Session, content: bytes) -> None:
    """壓縮後寫入資料庫。優先用無失真 PNG，保持條碼邊緣清晰。"""
    with Image.open(io.BytesIO(content)) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    # 透明背景補白，否則深色頁面上會掃不到
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image, mask=image.getchannel("A"))
    buffer, mime = io.BytesIO(), "image/png"
    flat.save(buffer, "PNG", optimize=True)
    if buffer.tell() > MAX_PNG_BYTES:
        buffer, mime = io.BytesIO(), "image/jpeg"
        flat.save(buffer, "JPEG", quality=90, optimize=True)
    value = f"data:{mime};base64,{base64.b64encode(buffer.getvalue()).decode()}"
    db.merge(AppSetting(key=SETTING_KEY, value=value))
    db.commit()


def remove(db: Session) -> bool:
    """刪除資料庫內保存的收款碼，回傳原本是否有紀錄。"""
    stored = db.get(AppSetting, SETTING_KEY)
    if stored is None:
        return False
    db.delete(stored)
    db.commit()
    return True
