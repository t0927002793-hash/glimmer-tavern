"""ElevenLabs 點數看板、黃紅燈告警、SHA-256 快取與包廂第 3 句自動節流測試。"""

from app import ai, elevenlabs_quota, main
from app.config import settings


def _login_admin(client):
    r = client.post("/api/v1/admin/login", json={"password": "test-admin-password"})
    assert r.status_code == 200


def test_admin_elevenlabs_quota_alert_levels_and_overview(client, monkeypatch):
    _login_admin(client)
    monkeypatch.setattr(settings, "elevenlabs_api_key", "sk_test_key")

    # 1. Green (>= 8000 remaining)
    monkeypatch.setattr(
        elevenlabs_quota,
        "_fetch_subscription_raw",
        lambda _k: {
            "tier": "starter",
            "character_count": 2000,
            "character_limit": 40000,
            "next_character_count_reset_unix": 1800731101,
        },
    )
    res = client.get("/api/v1/admin/elevenlabs-quota?refresh=true")
    assert res.status_code == 200
    q = res.json()
    assert q["available"] is True
    assert q["remaining_characters"] == 38000
    assert q["usage_percent"] == 5.0
    assert q["estimated_paid_orders"] == 38000 // 250
    assert q["alert_level"] == "green"
    assert q["lounge_throttle_active"] is False

    # Overview also includes elevenlabs_quota
    ov = client.get("/api/v1/admin/overview")
    assert ov.status_code == 200
    assert ov.json()["elevenlabs_quota"]["remaining_characters"] == 38000

    # 2. Yellow (< 8000 and >= 3000)
    monkeypatch.setattr(
        elevenlabs_quota,
        "_fetch_subscription_raw",
        lambda _k: {
            "tier": "starter",
            "character_count": 34000,
            "character_limit": 40000,
            "next_character_count_reset_unix": 1800731101,
        },
    )
    q_yellow = client.get("/api/v1/admin/elevenlabs-quota?refresh=true").json()
    assert q_yellow["remaining_characters"] == 6000
    assert q_yellow["alert_level"] == "yellow"
    assert q_yellow["lounge_throttle_active"] is True

    # 3. Red (< 3000)
    monkeypatch.setattr(
        elevenlabs_quota,
        "_fetch_subscription_raw",
        lambda _k: {
            "tier": "starter",
            "character_count": 38500,
            "character_limit": 40000,
            "next_character_count_reset_unix": 1800731101,
        },
    )
    q_red = client.get("/api/v1/admin/elevenlabs-quota?refresh=true").json()
    assert q_red["remaining_characters"] == 1500
    assert q_red["alert_level"] == "red"
    assert "Creator" in q_red["alert_message"]
    assert q_red["lounge_throttle_active"] is True

    # 4. Graceful fallback on API failure (no 500)
    def _boom(_k):
        raise RuntimeError("network down")

    monkeypatch.setattr(elevenlabs_quota, "_fetch_subscription_raw", _boom)
    q_err = client.get("/api/v1/admin/elevenlabs-quota?refresh=true")
    assert q_err.status_code == 200
    assert q_err.json()["available"] is False


def test_lounge_third_message_sha256_cache_avoids_duplicate_tts(client, monkeypatch):
    monkeypatch.setattr(settings, "elevenlabs_api_key", "sk_test_key")
    monkeypatch.setattr(
        elevenlabs_quota,
        "_fetch_subscription_raw",
        lambda _k: {"tier": "starter", "character_count": 1000, "character_limit": 40000},
    )
    monkeypatch.setattr(ai, "lounge_chat", lambda role, msg, hist, sample="": "一樣的深夜安慰回覆，慢慢來就好。")
    tts_calls = []

    def fake_tts(script, voice=None, gender=None):
        tts_calls.append(script)
        return b"\xff\xfb\x10\xc0" + b"\x01" * 160

    monkeypatch.setattr(ai, "synthesize_speech", fake_tts)

    # Visitor 1 hits message 3 -> generates TTS + writes SHA-256 cache
    monkeypatch.setattr(main, "client_ip", lambda _req: "10.0.0.1")
    for i in range(3):
        r = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": f"hi {i}"})
        assert r.status_code == 200
    assert len(tts_calls) == 1
    assert elevenlabs_quota.get_daily_free_lounge_tts_count() == 1

    # Visitor 2 gets identical reply text on message 3 -> hits SHA-256 cache, 0 extra TTS calls!
    client.cookies.clear()
    monkeypatch.setattr(main, "client_ip", lambda _req: "10.0.0.2")
    for i in range(3):
        r = client.post("/api/v1/lounge/chat", json={"role": "listener", "message": f"hello {i}"})
        assert r.status_code == 200
        if i == 2:
            assert r.json()["audio_url"].startswith("/api/v1/lounge/audio/")
    assert len(tts_calls) == 1
    assert elevenlabs_quota.get_daily_free_lounge_tts_count() == 1


def test_lounge_throttle_on_low_quota_switches_to_static_preset(client, monkeypatch):
    monkeypatch.setattr(settings, "elevenlabs_api_key", "sk_test_key")
    monkeypatch.setattr(
        elevenlabs_quota,
        "_fetch_subscription_raw",
        lambda _k: {"tier": "starter", "character_count": 26000, "character_limit": 40000},  # 14000 <= 15000
    )
    monkeypatch.setattr(ai, "lounge_chat", lambda role, msg, hist, sample="": f"獨特回覆 {msg}")
    tts_calls = []
    monkeypatch.setattr(ai, "synthesize_speech", lambda *a, **kw: (tts_calls.append(a), b"mp3")[1])

    last_url = None
    for i in range(3):
        r = client.post("/api/v1/lounge/chat", json={"role": "bartender", "message": f"m{i}"}, headers={"X-Forwarded-For": "10.0.0.9"})
        assert r.status_code == 200
        last_url = r.json()["audio_url"]

    assert len(tts_calls) == 0
    assert last_url in ("/audio/lounge-presets/bartender_1.mp3", "/audio/lounge-presets/bartender_2.mp3")


def test_lounge_throttle_on_daily_limit_switches_to_static_preset(client, monkeypatch):
    monkeypatch.setattr(settings, "elevenlabs_api_key", "sk_test_key")
    monkeypatch.setattr(
        elevenlabs_quota,
        "_fetch_subscription_raw",
        lambda _k: {"tier": "starter", "character_count": 1000, "character_limit": 40000},
    )
    elevenlabs_quota.set_daily_free_lounge_tts_count(50)
    monkeypatch.setattr(ai, "lounge_chat", lambda role, msg, hist, sample="": f"限流測試回覆 {msg}")
    tts_calls = []
    monkeypatch.setattr(ai, "synthesize_speech", lambda *a, **kw: (tts_calls.append(a), b"mp3")[1])

    last_url = None
    for i in range(3):
        r = client.post("/api/v1/lounge/chat", json={"role": "crush_sim", "message": f"c{i}"}, headers={"X-Forwarded-For": "10.0.0.10"})
        assert r.status_code == 200
        last_url = r.json()["audio_url"]

    assert len(tts_calls) == 0
    assert last_url in ("/audio/lounge-presets/crush_sim_1.mp3", "/audio/lounge-presets/crush_sim_2.mp3")
