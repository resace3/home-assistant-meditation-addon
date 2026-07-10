from conftest import start_session


def finish(bundle, headers, session_uuid, action, event_id):
    bundle.clock.advance(seconds=3)
    response = bundle.client.post(
        f"/api/v1/sessions/{session_uuid}/{action}",
        headers=headers,
        json={"event_id": event_id},
    )
    assert response.status_code == 200


def database_counts(bundle):
    with bundle.app.state.database.transaction() as connection:
        sessions = connection.execute(
            "SELECT COUNT(*) AS count FROM meditation_sessions"
        ).fetchone()["count"]
        events = connection.execute(
            "SELECT COUNT(*) AS count FROM session_events"
        ).fetchone()["count"]
    return sessions, events


def test_single_permanent_delete_requires_soft_delete_and_confirmation(
    app_bundle, mutation_headers
):
    session = start_session(app_bundle, mutation_headers, key="start:purge:single")
    finish(
        app_bundle,
        mutation_headers,
        session["session_uuid"],
        "complete",
        "complete:purge:single",
    )

    not_soft_deleted = app_bundle.client.post(
        f"/api/v1/sessions/{session['session_uuid']}/purge",
        headers=mutation_headers,
        json={"confirmation": "DELETE_SESSION_PERMANENTLY"},
    )
    assert not_soft_deleted.status_code == 409

    app_bundle.client.delete(
        f"/api/v1/sessions/{session['session_uuid']}", headers=mutation_headers
    )
    before = database_counts(app_bundle)
    wrong_confirmation = app_bundle.client.post(
        f"/api/v1/sessions/{session['session_uuid']}/purge",
        headers=mutation_headers,
        json={"confirmation": "yes"},
    )
    assert wrong_confirmation.status_code == 422
    assert database_counts(app_bundle) == before

    reconciliations = len(app_bundle.publisher.reconciliation_calls)
    purged = app_bundle.client.post(
        f"/api/v1/sessions/{session['session_uuid']}/purge",
        headers=mutation_headers,
        json={"confirmation": "DELETE_SESSION_PERMANENTLY"},
    )
    assert purged.status_code == 200
    assert purged.json() == {"deleted_sessions": 1, "deleted_events": 2}
    assert database_counts(app_bundle) == (0, 0)
    assert len(app_bundle.publisher.reconciliation_calls) == reconciliations + 1
    assert app_bundle.publisher.reconciliation_calls[-1]["last_session"] is None


def test_purge_all_is_atomic_and_refuses_while_a_session_is_active(
    app_bundle, mutation_headers
):
    terminal = start_session(app_bundle, mutation_headers, key="start:purge:terminal")
    finish(
        app_bundle,
        mutation_headers,
        terminal["session_uuid"],
        "stop",
        "stop:purge:terminal",
    )
    active = start_session(app_bundle, mutation_headers, key="start:purge:active")
    before = database_counts(app_bundle)

    blocked = app_bundle.client.post(
        "/api/v1/sessions/purge",
        headers=mutation_headers,
        json={"confirmation": "DELETE_ALL_MEDITATION_HISTORY"},
    )
    assert blocked.status_code == 409
    assert database_counts(app_bundle) == before

    finish(
        app_bundle,
        mutation_headers,
        active["session_uuid"],
        "complete",
        "complete:purge:active",
    )
    wrong = app_bundle.client.post(
        "/api/v1/sessions/purge",
        headers=mutation_headers,
        json={"confirmation": "DELETE_SESSION_PERMANENTLY"},
    )
    assert wrong.status_code == 422
    assert database_counts(app_bundle) == (2, 4)

    purged = app_bundle.client.post(
        "/api/v1/sessions/purge",
        headers=mutation_headers,
        json={"confirmation": "DELETE_ALL_MEDITATION_HISTORY"},
    )
    assert purged.status_code == 200
    assert purged.json() == {"deleted_sessions": 2, "deleted_events": 4}
    assert database_counts(app_bundle) == (0, 0)
