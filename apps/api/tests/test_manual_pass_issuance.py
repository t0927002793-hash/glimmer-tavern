"""後台一鍵手動核發通行碼（7 日 168 小時／單晚 24 小時）。"""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.db import SessionLocal, SevenDayPass
from sqlalchemy import select


def _login(client: TestClient) -> None:
    r = client.post("/api/v1/admin/login", json={"password": "test-admin-password"})
    assert r.status_code == 200, r.text


def test_manual_pass_requires_admin(client):
    assert client.post("/api/v1/admin/passes/manual", json={"plan": "seven_day"}).status_code == 401
    assert client.get("/api/v1/admin/passes/manual").status_code == 401


def test_manual_seven_day_pass_unlocks_lounge(client):
    _login(client)
    r = client.post("/api/v1/admin/passes/manual", json={"plan": "seven_day", "note": "IG @guest_a 末五碼 12345"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["code"].startswith("GLIMMER-")
    assert body["hours"] == 168
    span = datetime.fromisoformat(body["expires_at"]) - datetime.fromisoformat(body["starts_at"])
    assert span == timedelta(hours=168)
    v = client.post("/api/v1/lounge/verify-pass", json={"pass_code": body["code"].lower(), "visitor_id": "manual-7d"})
    assert v.status_code == 200, v.text
    assert v.json()["valid"] is True


def test_manual_single_night_pass_unlocks_lounge_and_lists(client):
    _login(client)
    r = client.post("/api/v1/admin/passes/manual", json={"plan": "single_night", "note": "LINE 小夜"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["hours"] == 24
    span = datetime.fromisoformat(body["expires_at"]) - datetime.fromisoformat(body["starts_at"])
    assert span == timedelta(hours=24)
    v = client.post("/api/v1/lounge/verify-pass", json={"pass_code": body["code"], "visitor_id": "manual-24h"})
    assert v.status_code == 200, v.text
    lst = client.get("/api/v1/admin/passes/manual")
    assert lst.status_code == 200
    found = [i for i in lst.json()["items"] if i["code"] == body["code"]]
    assert found and found[0]["note"] == "LINE 小夜" and found[0]["plan"] == "single_night" and found[0]["active"]


def test_manual_single_night_pass_expires_after_24h(client):
    _login(client)
    code = client.post("/api/v1/admin/passes/manual", json={"plan": "single_night"}).json()["code"]
    with SessionLocal() as db:
        row = db.scalar(select(SevenDayPass).where(SevenDayPass.code == code))
        row.expires_at = row.expires_at - timedelta(hours=25)
        db.commit()
    v = client.post("/api/v1/lounge/verify-pass", json={"pass_code": code})
    assert v.status_code == 403
