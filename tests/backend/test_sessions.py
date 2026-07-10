from conftest import start_session


def lifecycle(bundle, headers, session_uuid, action, event_id, position=None):
    body = {"event_id": event_id}
    if position is not None:
        body["listened_position_sec"] = position
    return bundle.client.post(
        f"/api/v1/sessions/{session_uuid}/{action}",
        headers=headers,
        json=body,
    )


def test_start_is_idempotent_in_database_and_external_side_effects(
    app_bundle, mutation_headers
):
    first = start_session(app_bundle, mutation_headers, key="start:idempotent:0001")
    second = start_session(app_bundle, mutation_headers, key="start:idempotent:0001")
    assert first["session_uuid"] == second["session_uuid"]
    assert len(app_bundle.publisher.session_calls) == 1
    assert app_bundle.publisher.session_calls[0]["action"] == "started"
    with app_bundle.app.state.database.transaction() as connection:
        count = connection.execute(
            "SELECT COUNT(*) AS count FROM meditation_sessions"
        ).fetchone()["count"]
    assert count == 1


def test_new_start_key_recovers_same_active_session_and_rejects_different_one(
    app_bundle, mutation_headers
):
    first = start_session(app_bundle, mutation_headers, key="start:double:0001")
    same = start_session(app_bundle, mutation_headers, key="start:double:0002")
    assert same["session_uuid"] == first["session_uuid"]
    assert len(app_bundle.publisher.session_calls) == 1

    conflict = app_bundle.client.post(
        "/api/v1/sessions",
        headers=mutation_headers,
        json={
            "meditation_id": 2,
            "sound_id": 1,
            "planned_duration_sec": 120,
            "idempotency_key": "start:double:0003",
        },
    )
    assert conflict.status_code == 409
    assert "Another meditation session is active" in conflict.text


def test_server_authoritative_pause_resume_complete_and_duplicate_events(
    app_bundle, mutation_headers
):
    session = start_session(
        app_bundle, mutation_headers, key="start:lifecycle:0001", duration=60
    )
    uuid = session["session_uuid"]

    app_bundle.clock.advance(seconds=10)
    heartbeat = lifecycle(
        app_bundle, mutation_headers, uuid, "heartbeat", "heartbeat:event:0001", 59
    )
    assert heartbeat.status_code == 200
    assert heartbeat.json()["listened_duration_sec"] == 10

    duplicate = lifecycle(
        app_bundle, mutation_headers, uuid, "heartbeat", "heartbeat:event:0001", 59
    )
    assert duplicate.json()["listened_duration_sec"] == 10

    app_bundle.clock.advance(seconds=20)
    paused = lifecycle(app_bundle, mutation_headers, uuid, "pause", "pause:event:0001")
    assert paused.json()["listened_duration_sec"] == 30
    assert paused.json()["is_playing"] is False

    app_bundle.clock.advance(seconds=100)
    paused_heartbeat = lifecycle(
        app_bundle, mutation_headers, uuid, "heartbeat", "heartbeat:event:0002"
    )
    assert paused_heartbeat.json()["listened_duration_sec"] == 30

    app_bundle.clock.advance(seconds=10)
    resumed = lifecycle(
        app_bundle, mutation_headers, uuid, "resume", "resume:event:0001"
    )
    assert resumed.json()["is_playing"] is True
    assert resumed.json()["paused_duration_sec"] == 110

    app_bundle.clock.advance(seconds=15)
    lifecycle(app_bundle, mutation_headers, uuid, "heartbeat", "heartbeat:event:0003")
    app_bundle.clock.advance(seconds=15)
    completed = lifecycle(
        app_bundle, mutation_headers, uuid, "complete", "complete:event:0001"
    )
    body = completed.json()
    assert body["status"] == "completed"
    assert body["completed"] is True
    assert body["listened_duration_sec"] == 60
    assert body["completion_percent"] == 100

    call_count = len(app_bundle.publisher.session_calls)
    repeated = lifecycle(
        app_bundle, mutation_headers, uuid, "complete", "complete:event:0001"
    )
    assert repeated.json() == body
    assert len(app_bundle.publisher.session_calls) == call_count


def test_single_delayed_heartbeat_is_capped_and_client_position_is_not_trusted(
    app_bundle, mutation_headers
):
    session = start_session(
        app_bundle, mutation_headers, key="start:heartbeat-cap", duration=300
    )
    app_bundle.clock.advance(seconds=40)
    response = lifecycle(
        app_bundle,
        mutation_headers,
        session["session_uuid"],
        "heartbeat",
        "heartbeat:delayed:1",
        300,
    )
    assert response.json()["listened_duration_sec"] == 30
    assert response.json()["completion_percent"] == 10


def test_early_stop_and_interrupted_recovery(app_bundle, mutation_headers):
    stopped = start_session(
        app_bundle, mutation_headers, key="start:stopped:0001", duration=100
    )
    app_bundle.clock.advance(seconds=12)
    result = lifecycle(
        app_bundle,
        mutation_headers,
        stopped["session_uuid"],
        "stop",
        "stop:event:0001",
    ).json()
    assert result["status"] == "stopped_early"
    assert result["listened_duration_sec"] == 12
    assert result["completed"] is False

    abandoned = start_session(
        app_bundle, mutation_headers, key="start:abandoned:0001", duration=100
    )
    app_bundle.clock.advance(seconds=10)
    heartbeat = lifecycle(
        app_bundle,
        mutation_headers,
        abandoned["session_uuid"],
        "heartbeat",
        "heartbeat:abandoned:1",
    ).json()
    app_bundle.clock.advance(seconds=46)
    recovered = app_bundle.client.get(
        f"/api/v1/sessions/{abandoned['session_uuid']}"
    ).json()
    assert recovered["status"] == "interrupted"
    assert recovered["ended_at"] == heartbeat["last_heartbeat_at"]
    assert recovered["listened_duration_sec"] == 10
    reconciled = app_bundle.publisher.reconciliation_calls[-1]
    assert reconciled["current_session"] is None
    assert reconciled["last_session"]["status"] == "interrupted"
    assert reconciled["current_phase"] == "idle"


def test_late_heartbeat_cannot_revive_an_abandoned_session(
    app_bundle, mutation_headers
):
    session = start_session(
        app_bundle, mutation_headers, key="start:late-heartbeat", duration=100
    )
    app_bundle.clock.advance(seconds=46)
    response = lifecycle(
        app_bundle,
        mutation_headers,
        session["session_uuid"],
        "heartbeat",
        "heartbeat:too-late",
    )
    assert response.status_code == 200
    assert response.json()["status"] == "interrupted"
    assert response.json()["listened_duration_sec"] == 0


def test_heartbeat_home_assistant_updates_are_throttled(app_bundle, mutation_headers):
    session = start_session(
        app_bundle, mutation_headers, key="start:throttle:0001", duration=100
    )
    assert len(app_bundle.publisher.session_calls) == 1
    app_bundle.clock.advance(seconds=10)
    lifecycle(
        app_bundle,
        mutation_headers,
        session["session_uuid"],
        "heartbeat",
        "heartbeat:throttle:1",
    )
    assert len(app_bundle.publisher.session_calls) == 1

    app_bundle.publisher.due = True
    app_bundle.clock.advance(seconds=10)
    lifecycle(
        app_bundle,
        mutation_headers,
        session["session_uuid"],
        "heartbeat",
        "heartbeat:throttle:2",
    )
    assert len(app_bundle.publisher.session_calls) == 2
    assert app_bundle.publisher.session_calls[-1]["action"] == "heartbeat"


def test_breathing_phase_bridge_records_started_paused_and_coalesces(
    app_bundle, mutation_headers
):
    session = start_session(app_bundle, mutation_headers, key="start:breathing:0001")
    uuid = session["session_uuid"]
    first = app_bundle.client.post(
        "/api/v1/breathing/phase",
        headers=mutation_headers,
        json={"phase": "inhale", "session_uuid": uuid},
    )
    second = app_bundle.client.post(
        "/api/v1/breathing/phase",
        headers=mutation_headers,
        json={"phase": "exhale", "session_uuid": uuid},
    )
    idle = app_bundle.client.post(
        "/api/v1/breathing/phase",
        headers=mutation_headers,
        json={"phase": "idle", "session_uuid": uuid},
    )
    assert first.status_code == second.status_code == idle.status_code == 200
    assert first.json()["published"] is True
    assert second.json()["published"] is False
    with app_bundle.app.state.database.transaction() as connection:
        event_types = [
            row["event_type"]
            for row in connection.execute(
                """
                SELECT event_type FROM session_events e
                JOIN meditation_sessions s ON s.id=e.session_id
                WHERE s.session_uuid=? AND event_type LIKE 'breathing_%'
                ORDER BY e.id
                """,
                (uuid,),
            ).fetchall()
        ]
    assert event_types == ["breathing_started", "breathing_phase", "breathing_paused"]
