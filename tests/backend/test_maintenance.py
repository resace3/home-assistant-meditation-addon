from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.main import create_app
from conftest import Clock, FakePublisher, MUTATION_HEADERS


def maintenance_app(tmp_path: Path, publisher: FakePublisher, clock: Clock):
    config = AppConfig(
        database_path=tmp_path / "data" / "meditation.db",
        static_dir=tmp_path,
        audio_dir=tmp_path,
        allow_direct=True,
        heartbeat_timeout_sec=45,
        heartbeat_cap_sec=30,
        recovery_interval_sec=0.02,
        supervisor_url="http://supervisor/core/api",
        app_version="test",
        frontend_version="test",
        timezone_name="America/New_York",
    )
    app = create_app(config, publisher=publisher)
    app.state.sessions.now_provider = clock.now
    return app


def test_background_worker_recovers_without_request_and_stops_cleanly(tmp_path: Path):
    publisher = FakePublisher()
    clock = Clock()
    app = maintenance_app(tmp_path, publisher, clock)

    with TestClient(app) as client:
        # Startup always reconciles a neutral, history-free state.
        startup = publisher.reconciliation_calls[-1]
        assert startup["current_session"] is None
        assert startup["last_session"] is None
        assert startup["stats"]["total_listened_sec"] == 0

        started = client.post(
            "/api/v1/sessions",
            headers=MUTATION_HEADERS,
            json={
                "meditation_id": 1,
                "sound_id": 1,
                "planned_duration_sec": 120,
                "idempotency_key": "start:background:0001",
            },
        ).json()
        publisher.reconciliation_event.clear()
        clock.advance(seconds=46)

        # No HTTP request is made after advancing the authoritative clock.
        assert publisher.reconciliation_event.wait(timeout=2)
        with app.state.database.transaction() as connection:
            row = connection.execute(
                "SELECT status FROM meditation_sessions WHERE session_uuid=?",
                (started["session_uuid"],),
            ).fetchone()
        assert row["status"] == "interrupted"
        recovered = publisher.reconciliation_calls[-1]
        assert recovered["current_session"] is None
        assert recovered["last_session"]["status"] == "interrupted"
        worker = app.state.recovery_task
        assert worker is not None and not worker.done()

    assert worker.done()
    assert app.state.recovery_task is None
    assert app.state.recovery_worker_stopped is True


def test_periodic_reconciliation_runs_when_entity_interval_is_due(tmp_path: Path):
    publisher = FakePublisher()
    clock = Clock()
    app = maintenance_app(tmp_path, publisher, clock)

    with TestClient(app):
        startup_count = len(publisher.reconciliation_calls)
        publisher.reconciliation_event.clear()
        publisher.due = True
        assert publisher.reconciliation_event.wait(timeout=2)
        publisher.due = False
        assert len(publisher.reconciliation_calls) > startup_count
        assert app.state.recovery_cycles >= 1

    assert app.state.recovery_worker_stopped is True
