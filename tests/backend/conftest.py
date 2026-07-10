from __future__ import annotations

import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "meditation"))

from app.config import AppConfig  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.time_utils import utc_string  # noqa: E402


MUTATION_HEADERS = {"X-Meditation-Request": "1"}


class Clock:
    def __init__(self) -> None:
        self.current = datetime(2026, 7, 6, 14, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self.current

    def advance(self, seconds: float = 0, days: float = 0) -> None:
        self.current += timedelta(seconds=seconds, days=days)


class FakePublisher:
    def __init__(self) -> None:
        self.session_calls: List[Dict[str, Any]] = []
        self.breathing_calls: List[Dict[str, Any]] = []
        self.reconciliation_calls: List[Dict[str, Any]] = []
        self.reconciliation_event = threading.Event()
        self.last_successful_update: Optional[str] = None
        self.last_full_entity_update: Optional[str] = None
        self.recent_errors: List[str] = []
        self.connection_state = "connected"
        self.enabled = True
        self.due = False
        self.latest_breathing_phase = "idle"

    def full_update_due(self, interval_sec: int) -> bool:
        return self.due

    async def publish_session(
        self,
        action: str,
        session: Dict[str, Any],
        stats: Dict[str, Any],
        entities_enabled: bool,
        fire_events: bool,
    ) -> bool:
        self.session_calls.append(
            {
                "action": action,
                "session": dict(session),
                "stats": dict(stats),
                "entities_enabled": entities_enabled,
                "fire_events": fire_events,
            }
        )
        self.last_successful_update = utc_string(datetime.now(timezone.utc))
        self.last_full_entity_update = self.last_successful_update
        return True

    async def publish_breathing_phase(
        self,
        phase: str,
        session_uuid: Optional[str],
        entities_enabled: bool,
        fire_events: bool,
    ) -> bool:
        self.remember_breathing_phase(phase)
        self.breathing_calls.append(
            {
                "phase": phase,
                "session_uuid": session_uuid,
                "entities_enabled": entities_enabled,
                "fire_events": fire_events,
            }
        )
        return True

    def remember_breathing_phase(self, phase: str) -> None:
        self.latest_breathing_phase = phase

    async def publish_reconciliation(
        self,
        stats: Dict[str, Any],
        current_session: Optional[Dict[str, Any]],
        last_session: Optional[Dict[str, Any]],
        current_phase: str,
        entities_enabled: bool,
    ) -> bool:
        self.latest_breathing_phase = current_phase
        self.reconciliation_calls.append(
            {
                "stats": dict(stats),
                "current_session": dict(current_session) if current_session else None,
                "last_session": dict(last_session) if last_session else None,
                "current_phase": current_phase,
                "entities_enabled": entities_enabled,
            }
        )
        self.last_successful_update = utc_string(datetime.now(timezone.utc))
        self.last_full_entity_update = self.last_successful_update
        self.reconciliation_event.set()
        return True


@dataclass
class AppBundle:
    client: TestClient
    app: Any
    clock: Clock
    publisher: FakePublisher
    database_path: Path
    static_dir: Path


@pytest.fixture
def app_bundle(tmp_path: Path):
    static_dir = tmp_path / "static"
    guidance = static_dir / "audio" / "guidance"
    ambient = static_dir / "audio" / "ambient"
    guidance.mkdir(parents=True)
    ambient.mkdir(parents=True)
    (static_dir / "index.html").write_text(
        "<!doctype html><title>Meditation test</title>", encoding="utf-8"
    )
    (guidance / "calm_relax.wav").write_bytes(b"RIFF-test-guidance")
    (ambient / "gentle_rain.wav").write_bytes(b"RIFF-test-ambient")
    database_path = tmp_path / "data" / "meditation.db"
    config = AppConfig(
        database_path=database_path,
        static_dir=static_dir,
        audio_dir=static_dir / "audio",
        allow_direct=True,
        heartbeat_timeout_sec=45,
        heartbeat_cap_sec=30,
        recovery_interval_sec=3600,
        supervisor_url="http://supervisor/core/api",
        app_version="test-version",
        frontend_version="test-frontend",
        timezone_name="America/New_York",
    )
    publisher = FakePublisher()
    clock = Clock()
    app = create_app(config, publisher=publisher)
    app.state.sessions.now_provider = clock.now
    app.state.now_string = lambda: utc_string(clock.now())
    with TestClient(app) as client:
        yield AppBundle(
            client=client,
            app=app,
            clock=clock,
            publisher=publisher,
            database_path=database_path,
            static_dir=static_dir,
        )


@pytest.fixture
def mutation_headers() -> Dict[str, str]:
    return dict(MUTATION_HEADERS)


def start_session(
    bundle: AppBundle,
    headers: Dict[str, str],
    key: str = "start:event:0001",
    duration: int = 120,
    meditation_id: int = 1,
    sound_id: Optional[int] = 1,
) -> Dict[str, Any]:
    response = bundle.client.post(
        "/api/v1/sessions",
        headers=headers,
        json={
            "meditation_id": meditation_id,
            "sound_id": sound_id,
            "planned_duration_sec": duration,
            "idempotency_key": key,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
