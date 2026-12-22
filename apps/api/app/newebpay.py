"""藍新金流 MPG 2.0：AES-256-CBC 加解密與 TradeSha 簽章。"""

import hashlib
import hmac
import json
import re
import time
from urllib.parse import urlencode

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

from .config import settings

VERSION = "2.0"
GATEWAYS = {
    "sandbox": "https://ccore.newebpay.com/MPG/mpg_gateway",
    "production": "https://core.newebpay.com/MPG/mpg_gateway",
}


class InvalidCallback(Exception):
    """簽章或內容無法通過驗證。"""


def _cipher() -> Cipher:
    return Cipher(
        algorithms.AES(settings.newebpay_hash_key.encode()), modes.CBC(settings.newebpay_hash_iv.encode())
    )


def encrypt(plaintext: str) -> str:
    padder = PKCS7(128).padder()
    padded = padder.update(plaintext.encode()) + padder.finalize()
    encryptor = _cipher().encryptor()
    return (encryptor.update(padded) + encryptor.finalize()).hex()


def decrypt(trade_info: str) -> str:
    decryptor = _cipher().decryptor()
    padded = decryptor.update(bytes.fromhex(trade_info)) + decryptor.finalize()
    unpadder = PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode()


def trade_sha(trade_info: str) -> str:
    raw = f"HashKey={settings.newebpay_hash_key}&{trade_info}&HashIV={settings.newebpay_hash_iv}"
    return hashlib.sha256(raw.encode()).hexdigest().upper()


def build_form(merchant_order_no: str, amount: int, description: str) -> dict:
    """產生前端要自動送出的 MPG 表單。"""
    site = settings.site_url
    params = {
        "MerchantID": settings.newebpay_merchant_id,
        "RespondType": "JSON",
        "TimeStamp": int(time.time()),
        "Version": VERSION,
        "LangType": "zh-tw",
        "MerchantOrderNo": merchant_order_no,
        "Amt": amount,
        "ItemDesc": description,
        "LoginType": 0,
        "ReturnURL": f"{site}/api/v1/payments/newebpay/return",
        "NotifyURL": f"{site}/api/v1/payments/newebpay/notify",
        "ClientBackURL": f"{site}/app",
    }
    for method in re.split(r"[,\s]+", settings.newebpay_payment_methods.strip()):
        if method:
            params[method.upper()] = 1
    trade_info = encrypt(urlencode(params))
    return {
        "action": GATEWAYS[settings.newebpay_env],
        "fields": {
            "MerchantID": settings.newebpay_merchant_id,
            "TradeInfo": trade_info,
            "TradeSha": trade_sha(trade_info),
            "Version": VERSION,
            "EncryptType": "0",
        },
    }


def parse_callback(trade_info: str, signature: str) -> dict:
    """先驗簽、後解密；任一步驟失敗即拒絕。"""
    expected = trade_sha(trade_info)
    if not hmac.compare_digest(expected.encode(), signature.upper().encode()):
        raise InvalidCallback("TradeSha 驗證失敗")
    try:
        payload = json.loads(decrypt(trade_info))
    except ValueError as exc:
        raise InvalidCallback("TradeInfo 解密失敗") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("Result"), dict):
        raise InvalidCallback("TradeInfo 格式不正確")
    if payload["Result"].get("MerchantID") != settings.newebpay_merchant_id:
        raise InvalidCallback("商店代號不符")
    return payload
