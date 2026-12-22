"""TWQR 防重放、藍新簽章與冪等入帳、管理員審核。"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import parse_qs

import pytest
from sqlalchemy import func, select

from app import newebpay
from app.config import settings
from app.db import LedgerEntry, Order, SevenDayPass, WalletAccount
from app.ledger import TAIPEI

from .conftest import png, receipt


def cash_entries(db, order_no):
    db.expire_all()
    return db.scalars(
        select(LedgerEntry.entry_type).where(LedgerEntry.order_no == order_no, LedgerEntry.amount > 0)
    ).all()


def revenue(db):
    db.expire_all()
    return db.scalar(select(WalletAccount.balance))


# --- TWQR -----------------------------------------------------------------


def test_twqr_approves_and_unlocks(new_order, upload_receipt, db):
    order_no, headers = new_order()
    body = upload_receipt(order_no, headers, receipt()).json()
    assert body["result"] == "APPROVED"
    assert body["order"]["status"] == "PAID" and body["order"]["report"]["overview"]
    assert cash_entries(db, order_no) == ["CASH_IN"]


def test_twqr_rejects_reused_image_across_orders(new_order, upload_receipt, db):
    image = png()
    first, headers = new_order()
    assert upload_receipt(first, headers, receipt(), image).json()["result"] == "APPROVED"
    second, headers = new_order()
    response = upload_receipt(second, headers, receipt(), image)
    assert response.status_code == 409
    assert db.get(Order, second).status == "PENDING"


def test_twqr_concurrent_same_image_settles_once(new_order, upload_receipt, db):
    order_no, headers = new_order()
    image, reading = png(), receipt()
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: upload_receipt(order_no, headers, reading, image).status_code, range(6)))
    assert codes.count(200) == 1 and codes.count(409) == 5
    assert cash_entries(db, order_no) == ["CASH_IN"]


def test_twqr_rejects_same_transaction_in_different_image(new_order, upload_receipt, db):
    first, headers = new_order()
    reading = receipt(transaction_ref="fb-9988 7766")
    assert upload_receipt(first, headers, reading).json()["result"] == "APPROVED"
    second, headers = new_order()
    body = upload_receipt(second, headers, receipt(transaction_ref="FB99887766")).json()
    assert body["result"] == "REJECTED" and "report" not in body["order"]
    assert cash_entries(db, second) == []


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"amount": 1}, "REJECTED"),
        ({"amount": 599}, "REJECTED"),
        ({"transaction_success": False}, "REJECTED"),
        ({"is_transfer_receipt": False}, "REJECTED"),
        ({"payee_account_digits": "99999"}, "REJECTED"),
        ({"transaction_time": (datetime.now(TAIPEI) - timedelta(hours=2)).isoformat()}, "REJECTED"),
        ({"confidence": 0.84}, "PENDING_MANUAL"),
        ({"amount": 1, "confidence": 0.5}, "PENDING_MANUAL"),
        ({"amount": None}, "PENDING_MANUAL"),
        ({"transaction_time": None}, "PENDING_MANUAL"),
        ({"transaction_time": (datetime.now(TAIPEI) + timedelta(hours=3)).isoformat()}, "PENDING_MANUAL"),
        ({"transaction_ref": None}, "PENDING_MANUAL"),
        ({"payee_name": "王○明"}, "PENDING_MANUAL"),
        ({"payee_account_digits": None, "payee_name": None}, "PENDING_MANUAL"),
        ({"signs_of_editing": True}, "PENDING_MANUAL"),
        ({"payee_account_digits": "***345"}, "APPROVED"),
        ({"payee_name": None}, "APPROVED"),
    ],
)
def test_twqr_decision_rules(new_order, upload_receipt, db, overrides, expected):
    order_no, headers = new_order()
    body = upload_receipt(order_no, headers, receipt(**overrides)).json()
    assert body["result"] == expected
    assert cash_entries(db, order_no) == (["CASH_IN"] if expected == "APPROVED" else [])


def test_twqr_without_payee_settings_never_auto_approves(new_order, upload_receipt, monkeypatch):
    monkeypatch.setattr(settings, "twqr_account_last5", "")
    monkeypatch.setattr(settings, "twqr_account_name", "")
    order_no, headers = new_order()
    assert upload_receipt(order_no, headers, receipt()).json()["result"] == "PENDING_MANUAL"


def test_receipt_reading_rejects_nan_confidence():
    with pytest.raises(ValueError):
        receipt(confidence=float("nan"))


def test_twqr_ai_failure_goes_to_manual(new_order, upload_receipt):
    order_no, headers = new_order()
    assert upload_receipt(order_no, headers, None).json()["order"]["status"] == "PENDING_MANUAL"


def test_payment_mode_gates_channels(client, new_order, upload_receipt, monkeypatch):
    order_no, headers = new_order()
    monkeypatch.setattr(settings, "payment_mode", "NEWEBPAY")
    assert upload_receipt(order_no, headers, receipt()).status_code == 403
    monkeypatch.setattr(settings, "payment_mode", "TWQR_AI")
    response = client.post("/api/v1/payments/newebpay/create", json={"order_no": order_no}, headers=headers)
    assert response.status_code == 403


# --- 藍新 -----------------------------------------------------------------


def create_payment(client, order_no, headers):
    form = client.post("/api/v1/payments/newebpay/create", json={"order_no": order_no}, headers=headers).json()
    params = {key: value[0] for key, value in parse_qs(newebpay.decrypt(form["fields"]["TradeInfo"])).items()}
    return form, params


def callback(params, *, trade_no, status="SUCCESS", **overrides):
    result = {
        "MerchantID": settings.newebpay_merchant_id,
        "Amt": int(params["Amt"]),
        "TradeNo": trade_no,
        "MerchantOrderNo": params["MerchantOrderNo"],
        **overrides,
    }
    info = newebpay.encrypt(json.dumps({"Status": status, "Message": "", "Result": result}))
    return {"TradeInfo": info, "TradeSha": newebpay.trade_sha(info)}


def notify(client, data):
    return client.post("/api/v1/payments/newebpay/notify", data=data)


def test_newebpay_form_matches_mpg_spec(client, new_order):
    order_no, headers = new_order("PASS_599")
    form, params = create_payment(client, order_no, headers)
    assert form["action"] == "https://ccore.newebpay.com/MPG/mpg_gateway"
    assert form["fields"]["TradeSha"] == newebpay.trade_sha(form["fields"]["TradeInfo"])
    assert params["Amt"] == "599" and params["Version"] == "2.0" and params["CREDIT"] == "1"
    assert len(params["MerchantOrderNo"]) <= 30
    assert params["MerchantOrderNo"].replace("_", "").isalnum()
    _, again = create_payment(client, order_no, headers)
    assert again["MerchantOrderNo"] != params["MerchantOrderNo"]


def test_newebpay_rejects_bad_signature_and_mismatch(client, new_order, db):
    order_no, headers = new_order()
    _, params = create_payment(client, order_no, headers)
    good = callback(params, trade_no="T-BAD")
    tampered = good["TradeInfo"][:-1] + ("0" if good["TradeInfo"][-1] != "0" else "1")
    bad_requests = [
        {**good, "TradeSha": "0" * 64},
        {**good, "TradeInfo": tampered},
        {"TradeInfo": "zz", "TradeSha": newebpay.trade_sha("zz")},
        callback(params, trade_no="T-BAD", Amt=1),
        callback(params, trade_no="T-BAD", MerchantID="OTHER"),
        callback(params, trade_no="T-BAD", MerchantOrderNo="UNKNOWN"),
    ]
    assert [notify(client, data).status_code for data in bad_requests] == [400] * 6
    assert notify(client, callback(params, trade_no="T-BAD", status="MPG03009")).status_code == 200
    assert db.get(Order, order_no).status == "PENDING" and cash_entries(db, order_no) == []


def test_newebpay_replay_settles_once(client, new_order, db):
    before = revenue(db)
    order_no, headers = new_order("PASS_599")
    _, params = create_payment(client, order_no, headers)
    data = callback(params, trade_no="T-REPLAY")
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: notify(client, data).status_code, range(6)))
    assert codes == [200] * 6
    returned = client.post("/api/v1/payments/newebpay/return", data=data, follow_redirects=False)
    assert returned.status_code == 303
    assert returned.headers["location"] == f"http://localhost:3000/app?order={order_no}&payment=success"
    assert cash_entries(db, order_no) == ["CASH_IN"]
    assert revenue(db) - before == 599
    passes = select(func.count()).where(SevenDayPass.source_order_no == order_no)
    assert db.scalar(passes) == 1
    assert client.get(f"/api/v1/orders/{order_no}", headers=headers).json()["status"] == "PAID"


def test_newebpay_uses_attempt_snapshot_and_flags_double_payment(client, new_order, db):
    order_no, headers = new_order("PASS_599")
    _, first = create_payment(client, order_no, headers)
    client.post(
        f"/api/v1/orders/{order_no}/checkout",
        json={"plan_code": "SINGLE_199", "agree_terms": True},
        headers=headers,
    )
    _, second = create_payment(client, order_no, headers)
    assert notify(client, callback(first, trade_no="T-FIRST")).status_code == 200
    db.expire_all()
    assert db.get(Order, order_no).plan_code == "PASS_599"
    assert notify(client, callback(second, trade_no="T-SECOND")).status_code == 200
    assert sorted(cash_entries(db, order_no)) == ["CASH_IN", "DUPLICATE_PAYMENT"]


def test_newebpay_failed_return_redirects(client):
    response = client.post("/api/v1/payments/newebpay/return", data={"Status": "FAIL"}, follow_redirects=False)
    assert response.headers["location"].endswith("/app?payment=failed")


# --- 管理後台 -------------------------------------------------------------


def login(client):
    response = client.post("/api/v1/admin/login", json={"password": "test-admin-password"})
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"] and "SameSite=strict" in response.headers["set-cookie"]


def test_admin_requires_login_and_limits_attempts(client):
    assert client.get("/api/v1/admin/overview").status_code == 401
    client.cookies.set("glimmer_admin", "9999999999.abc.forged")
    assert client.get("/api/v1/admin/overview").status_code == 401
    codes = [client.post("/api/v1/admin/login", json={"password": "x"}).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_admin_approves_manual_receipt_once(client, new_order, upload_receipt, db):
    order_no, headers = new_order("PASS_599")
    image = png()
    upload_receipt(order_no, headers, receipt(amount=599, confidence=0.4), image)
    login(client)
    item = next(r for r in client.get("/api/v1/admin/overview").json()["receipts"] if r["order_no"] == order_no)
    assert client.get(f"/api/v1/admin/receipts/{item['id']}/image").content == image
    url = f"/api/v1/admin/receipts/{item['id']}/approve"
    assert client.post(url).json() == {"result": "PAID"}
    assert client.post(url).status_code == 409
    assert cash_entries(db, order_no) == ["CASH_IN"]
    order = client.get(f"/api/v1/orders/{order_no}", headers=headers).json()
    assert order["status"] == "PAID" and order["pass"]["code"].startswith("GLIMMER-")


def test_admin_reject_returns_order_to_pending(client, new_order, upload_receipt, db):
    order_no, headers = new_order()
    upload_receipt(order_no, headers, None)
    login(client)
    item = next(r for r in client.get("/api/v1/admin/overview").json()["receipts"] if r["order_no"] == order_no)
    assert client.post(f"/api/v1/admin/receipts/{item['id']}/reject").status_code == 200
    db.expire_all()
    assert db.get(Order, order_no).status == "PENDING"
    assert upload_receipt(order_no, headers, receipt()).json()["result"] == "APPROVED"
