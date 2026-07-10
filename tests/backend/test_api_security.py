from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.main import create_app


def test_health_catalog_and_security_headers(app_bundle):
    response = app_bundle.client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": "test-version",
        "schema_version": 2,
        "database": "ok",
    }
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'self'" in response.headers["content-security-policy"]

    meditations = app_bundle.client.get("/api/v1/meditations").json()
    sounds = app_bundle.client.get("/api/v1/sounds").json()
    assert len(meditations) == 5
    assert len(sounds) == 5
    assert meditations[0]["audio_url"] == "static/audio/guidance/calm_relax.wav"
    assert sounds[0]["audio_url"] == "static/audio/ambient/gentle_rain.wav"
    assert all("/data" not in item["audio_url"] for item in meditations + sounds)


def test_mutation_header_gate_and_safe_validation(app_bundle):
    payload = {
        "meditation_id": 1,
        "sound_id": 1,
        "planned_duration_sec": 60,
        "idempotency_key": "start:security:1",
    }
    blocked = app_bundle.client.post("/api/v1/sessions", json=payload)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "mutation_header_required"

    invalid = app_bundle.client.post(
        "/api/v1/sessions",
        headers={"X-Meditation-Request": "1"},
        json={**payload, "planned_duration_sec": "secret-invalid-value"},
    )
    assert invalid.status_code == 422
    assert "secret-invalid-value" not in invalid.text


def test_spa_fallback_never_masks_api_errors_and_static_audio_serves(app_bundle):
    api_missing = app_bundle.client.get("/api/v1/does-not-exist")
    assert api_missing.status_code == 404
    assert api_missing.json()["error"]["code"] == "not_found"
    assert "Meditation test" not in api_missing.text

    frontend = app_bundle.client.get("/history/deep-link")
    assert frontend.status_code == 200
    assert "Meditation test" in frontend.text

    audio = app_bundle.client.get("/static/audio/guidance/calm_relax.wav")
    assert audio.status_code == 200
    assert audio.content.startswith(b"RIFF")
    mapped_audio = app_bundle.client.get("/api/v1/audio/meditations/calm-relax")
    assert mapped_audio.status_code == 200
    unknown_audio = app_bundle.client.get("/api/v1/audio/meditations/not-real")
    assert unknown_audio.status_code == 404


def test_production_ingress_source_enforcement(tmp_path: Path):
    config = AppConfig(
        database_path=tmp_path / "db.sqlite",
        static_dir=tmp_path,
        audio_dir=tmp_path,
        allow_direct=False,
        heartbeat_timeout_sec=45,
        heartbeat_cap_sec=30,
        recovery_interval_sec=3600,
        supervisor_url="http://supervisor/core/api",
        app_version="test",
        frontend_version="test",
        timezone_name="UTC",
    )
    app = create_app(config)
    with TestClient(app) as direct:
        assert direct.get("/").status_code == 403
        assert direct.get("/api/v1/health").status_code == 403
    with TestClient(app, client=("172.30.32.2", 8123)) as ingress:
        assert ingress.get("/api/v1/health").status_code == 200
