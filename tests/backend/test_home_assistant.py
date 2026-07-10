import asyncio
import json

import httpx

from app.services.home_assistant import HomeAssistantPublisher


def sample_session():
    return {
        "session_uuid": "00000000-0000-4000-8000-000000000001",
        "meditation_name": "Calm & Relax",
        "sound_name": "Gentle Rain",
        "started_at": "2026-07-06T14:00:00.000Z",
        "ended_at": None,
        "planned_duration_sec": 600,
        "listened_duration_sec": 120.0,
        "completion_percent": 20.0,
        "status": "in_progress",
        "is_playing": False,
    }


def sample_stats():
    return {
        "listened_sec_today": 120.0,
        "listened_sec_this_week": 600.0,
        "sessions_today": 1,
        "sessions_this_week": 3,
        "current_streak_days": 2,
        "longest_streak_days": 7,
    }


def test_home_assistant_state_and_event_publishing_uses_server_token_safely():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    publisher = HomeAssistantPublisher(
        "http://supervisor/core/api",
        token="super-secret-token",
        transport=httpx.MockTransport(handler),
    )
    published = asyncio.run(
        publisher.publish_session(
            "paused", sample_session(), sample_stats(), True, True
        )
    )
    assert published is True
    assert publisher.connection_state == "connected"
    assert len(requests) == 11
    assert all(
        request.headers["authorization"] == "Bearer super-secret-token"
        for request in requests
    )
    by_path = {request.url.path: json.loads(request.content) for request in requests}
    assert (
        by_path["/core/api/states/binary_sensor.meditation_session_active"]["state"]
        == "on"
    )
    assert (
        by_path["/core/api/states/sensor.meditation_current_phase"]["state"] == "paused"
    )
    assert (
        by_path["/core/api/states/sensor.meditation_total_minutes_today"]["attributes"][
            "state_class"
        ]
        == "total_increasing"
    )
    assert (
        by_path["/core/api/states/sensor.meditation_current_streak"]["attributes"][
            "state_class"
        ]
        == "measurement"
    )
    assert (
        "state_class"
        not in by_path["/core/api/states/sensor.meditation_longest_streak"][
            "attributes"
        ]
    )
    assert (
        "state_class"
        not in by_path["/core/api/states/sensor.meditation_last_session_duration"][
            "attributes"
        ]
    )
    assert "/core/api/events/meditation_session_paused" in by_path
    assert publisher.full_update_due(3600) is False


def test_home_assistant_failure_is_nonfatal_and_diagnostics_are_sanitized():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="response that must not be exposed")

    publisher = HomeAssistantPublisher(
        "http://private-supervisor/core/api",
        token="never-log-this-token",
        transport=httpx.MockTransport(handler),
    )
    published = asyncio.run(
        publisher.publish_session(
            "completed", sample_session(), sample_stats(), True, True
        )
    )
    assert published is False
    assert publisher.connection_state == "unavailable"
    errors = " ".join(publisher.recent_errors)
    assert "HTTPStatusError" in errors
    assert "never-log-this-token" not in errors
    assert "private-supervisor" not in errors
    assert "response that must not be exposed" not in errors
    assert publisher.full_update_due(3600) is False


def test_clean_reconciliation_publishes_neutral_states_without_phantom_history():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    publisher = HomeAssistantPublisher(
        "http://supervisor/core/api",
        token="test-token",
        transport=httpx.MockTransport(handler),
    )
    assert asyncio.run(
        publisher.publish_reconciliation(sample_stats(), None, None, "idle", True)
    )
    by_path = {request.url.path: json.loads(request.content) for request in requests}
    assert (
        by_path["/core/api/states/binary_sensor.meditation_session_active"]["state"]
        == "off"
    )
    assert (
        by_path["/core/api/states/sensor.meditation_current_phase"]["state"] == "idle"
    )
    assert (
        by_path["/core/api/states/sensor.meditation_last_session_name"]["state"]
        == "unknown"
    )
    assert (
        "session_uuid"
        not in by_path["/core/api/states/sensor.meditation_last_session_name"][
            "attributes"
        ]
    )


def test_full_heartbeat_publish_preserves_latest_breathing_phase():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    publisher = HomeAssistantPublisher(
        "http://supervisor/core/api",
        token="test-token",
        transport=httpx.MockTransport(handler),
    )
    playing = {**sample_session(), "is_playing": True}
    asyncio.run(
        publisher.publish_session("started", playing, sample_stats(), True, True)
    )
    asyncio.run(
        publisher.publish_breathing_phase(
            "inhale", playing["session_uuid"], True, False
        )
    )
    requests.clear()

    asyncio.run(
        publisher.publish_session("heartbeat", playing, sample_stats(), True, False)
    )
    by_path = {request.url.path: json.loads(request.content) for request in requests}
    assert (
        by_path["/core/api/states/sensor.meditation_current_phase"]["state"] == "inhale"
    )
