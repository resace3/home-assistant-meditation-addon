from app.main import create_app
from conftest import FakePublisher
from fastapi.testclient import TestClient


def test_settings_update_is_strict_validated_and_persistent(
    app_bundle, mutation_headers
):
    response = app_bundle.client.put(
        "/api/v1/settings",
        headers=mutation_headers,
        json={
            "inhale_sec": 8,
            "hold_sec": 2,
            "exhale_sec": 10,
            "pause_sec": 1,
            "breathing_cue_sound_enabled": True,
            "reduced_motion_override": "allow",
            "sound_volume": 0.42,
        },
    )
    assert response.status_code == 200, response.text
    settings = response.json()
    assert settings["inhale_sec"] == 8
    assert settings["breathing_cue_sound_enabled"] is True
    assert settings["reduced_motion_override"] == "allow"
    assert settings["sound_volume"] == 0.42
    assert settings["database_location"] == "/data/meditation.db"

    config = app_bundle.app.state.config
    replacement = create_app(config, publisher=FakePublisher())
    with TestClient(replacement) as client:
        persisted = client.get("/api/v1/settings").json()
    assert persisted["inhale_sec"] == 8
    assert persisted["sound_volume"] == 0.42


def test_settings_reject_unknown_wrong_type_ranges_and_references(
    app_bundle, mutation_headers
):
    invalid_payloads = [
        {"inhale_sec": 0},
        {"hold_sec": 21},
        {"sound_volume": 2.0},
        {"end_chime_enabled": "yes"},
        {"reduced_motion_override": "full"},
        {"unknown_setting": True},
        {},
    ]
    for payload in invalid_payloads:
        response = app_bundle.client.put(
            "/api/v1/settings", headers=mutation_headers, json=payload
        )
        assert response.status_code == 422, (payload, response.text)

    missing = app_bundle.client.put(
        "/api/v1/settings",
        headers=mutation_headers,
        json={"default_meditation_id": 9999},
    )
    assert missing.status_code == 404
    assert (
        missing.json()["error"]["message"] == "The selected meditation does not exist"
    )


def test_reset_breathing_and_all_settings(app_bundle, mutation_headers):
    assert app_bundle.client.get("/api/v1/settings").json()["default_duration_sec"] == 300
    app_bundle.client.put(
        "/api/v1/settings",
        headers=mutation_headers,
        json={"inhale_sec": 12, "sound_volume": 0.1},
    )
    breathing = app_bundle.client.post(
        "/api/v1/settings/breathing/reset", headers=mutation_headers
    )
    assert breathing.status_code == 200
    assert breathing.json()["inhale_sec"] == 4
    assert breathing.json()["exhale_sec"] == 6
    assert breathing.json()["sound_volume"] == 0.1

    reset = app_bundle.client.post("/api/v1/settings/reset", headers=mutation_headers)
    assert reset.status_code == 200
    assert reset.json()["sound_volume"] == 0.7
    assert reset.json()["default_meditation_id"] == 1
    assert reset.json()["default_duration_sec"] == 300


def test_retention_soft_deletes_only_old_terminal_sessions(
    app_bundle, mutation_headers
):
    from conftest import start_session

    old = start_session(app_bundle, mutation_headers, key="start:retention:old")
    app_bundle.clock.advance(seconds=5)
    stopped = app_bundle.client.post(
        f"/api/v1/sessions/{old['session_uuid']}/stop",
        headers=mutation_headers,
        json={"event_id": "stop:retention:old"},
    )
    assert stopped.status_code == 200
    app_bundle.clock.advance(days=10)
    active = start_session(app_bundle, mutation_headers, key="start:retention:active")

    updated = app_bundle.client.put(
        "/api/v1/settings",
        headers=mutation_headers,
        json={"retention_days": 7},
    )
    assert updated.status_code == 200
    history = app_bundle.client.get("/api/v1/sessions").json()
    assert history["total"] == 1
    assert history["items"][0]["session_uuid"] == active["session_uuid"]
    with app_bundle.app.state.database.transaction() as connection:
        row = connection.execute(
            "SELECT deleted_at FROM meditation_sessions WHERE session_uuid=?",
            (old["session_uuid"],),
        ).fetchone()
    assert row["deleted_at"] is not None
