"""收款碼三層來源、後台上傳權限、Render 網址推導與來源 IP。"""

import base64
import io

import pytest
from PIL import Image
from sqlalchemy import delete, inspect

from app import qr_image
from app.config import QR_DIR, Settings, settings
from app.db import AppSetting, engine, init_db

from .conftest import png

URL = "/api/v1/payments/twqr/qr-image"
UPLOAD = "/api/v1/admin/twqr/image"


def data_url(content: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(content).decode()


@pytest.fixture(autouse=True)
def clean(db, monkeypatch):
    def reset():
        db.execute(delete(AppSetting))
        db.commit()
        (QR_DIR / "fubon_twqr.png").unlink(missing_ok=True)

    monkeypatch.setattr(settings, "twqr_image_data_url", "")
    reset()
    yield
    reset()


def login(client):
    assert client.post("/api/v1/admin/login", json={"password": "test-admin-password"}).status_code == 200


def upload(client, content):
    return client.post(UPLOAD, files={"image": ("qr.png", content, "image/png")})


def test_qr_missing_returns_404(client):
    assert client.get(URL).status_code == 404


def test_qr_from_environment_data_url(client, new_order, monkeypatch):
    content = png()
    monkeypatch.setattr(settings, "twqr_image_data_url", data_url(content))
    response = client.get(URL)
    assert response.status_code == 200 and response.content == content
    assert response.headers["content-type"] == "image/png"
    order_no, headers = new_order(plan=None)
    panel = client.post(
        f"/api/v1/orders/{order_no}/checkout", json={"plan_code": "SINGLE_199", "agree_terms": True}, headers=headers
    ).json()["twqr"]
    assert client.get(panel["image_url"]).content == content


def test_qr_from_environment_https_url_redirects(client, monkeypatch):
    monkeypatch.setattr(settings, "twqr_image_data_url", "https://example.com/qr.png")
    response = client.get(URL, follow_redirects=False)
    assert response.status_code == 302 and response.headers["location"] == "https://example.com/qr.png"


@pytest.mark.parametrize(
    "value",
    [
        "http://example.com/qr.png",
        "javascript:alert(1)",
        "data:image/png;base64,@@@",
        "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload='alert(1)'/>").decode(),
        "data:text/html;base64,PGI+",
    ],
)
def test_invalid_environment_value_falls_back_to_file(client, monkeypatch, value):
    monkeypatch.setattr(settings, "twqr_image_data_url", value)
    assert client.get(URL).status_code == 404
    content = png()
    (QR_DIR / "fubon_twqr.png").write_bytes(content)
    assert client.get(URL).content == content


def test_upload_requires_admin(client, db):
    assert upload(client, png()).status_code == 401
    client.cookies.set("glimmer_admin", "9999999999.abc.forged")
    assert upload(client, png()).status_code == 401
    assert db.get(AppSetting, qr_image.SETTING_KEY) is None


def test_admin_upload_overrides_environment_and_replaces_previous(client, monkeypatch):
    monkeypatch.setattr(settings, "twqr_image_data_url", data_url(png()))
    login(client)
    assert client.get("/api/v1/admin/overview").json()["twqr_image"]["source"] == "environment"
    first = upload(client, png()).json()
    assert first["source"] == "database"
    second = upload(client, png()).json()
    assert second["url"] != first["url"]
    assert client.get("/api/v1/admin/overview").json()["twqr_image"] == second
    assert upload(client, b"not an image").status_code == 415
    assert client.get("/api/v1/admin/overview").json()["twqr_image"] == second


def test_upload_is_resized_and_flattened(client):
    buffer = io.BytesIO()
    Image.new("RGBA", (2400, 3000), (0, 0, 0, 0)).save(buffer, "PNG")
    login(client)
    assert upload(client, buffer.getvalue()).status_code == 200
    with Image.open(io.BytesIO(client.get(URL).content)) as image:
        assert image.size == (960, 1200) and image.getpixel((0, 0)) == (255, 255, 255)


def test_existing_database_gains_new_table():
    AppSetting.__table__.drop(engine)
    init_db()
    assert inspect(engine).has_table("app_settings")


def test_site_url_derivation(monkeypatch):
    for name in ("DOMAIN", "NEXT_PUBLIC_SITE_URL", "RENDER_EXTERNAL_URL"):
        monkeypatch.delenv(name, raising=False)
    local = Settings(_env_file=None)
    assert (local.site_url, local.domain, local.is_local) == ("http://localhost:3000", "localhost", True)

    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://glimmer-tavern.onrender.com")
    monkeypatch.setenv("NEXT_PUBLIC_SITE_URL", "")
    render = Settings(_env_file=None)
    assert render.site_url == "https://glimmer-tavern.onrender.com"
    assert render.domain == "glimmer-tavern.onrender.com" and not render.is_local

    monkeypatch.setenv("NEXT_PUBLIC_SITE_URL", "https://tavern.example.com")
    custom = Settings(_env_file=None)
    assert custom.site_url == "https://tavern.example.com" and custom.domain == "tavern.example.com"


def test_rate_limit_uses_cloudflare_ip_only_on_render(client, monkeypatch):
    def attempts(count):
        return [
            client.post(
                "/api/v1/admin/login",
                json={"password": "x"},
                headers={"CF-Connecting-IP": f"203.0.113.{n}", "X-Forwarded-For": f"198.51.100.{n}"},
            ).status_code
            for n in range(count)
        ]

    assert attempts(11)[-1] == 429  # 非 Render：偽造標頭無效
    monkeypatch.setattr(settings, "render_external_url", "https://glimmer-tavern.onrender.com")
    assert attempts(11) == [401] * 11


def test_overview_warns_about_ephemeral_storage(client, monkeypatch):
    login(client)
    assert client.get("/api/v1/admin/overview").json()["ephemeral_storage"] is False
    monkeypatch.setattr(settings, "render_external_url", "https://glimmer-tavern.onrender.com")
    expected = engine.dialect.name == "sqlite"
    assert client.get("/api/v1/admin/overview").json()["ephemeral_storage"] is expected
