from datetime import datetime, timezone

from conftest import start_session


def finish_after(bundle, headers, session, seconds, event_id):
    bundle.clock.advance(seconds=seconds)
    response = bundle.client.post(
        f"/api/v1/sessions/{session['session_uuid']}/complete",
        headers=headers,
        json={"event_id": event_id},
    )
    assert response.status_code == 200
    return response.json()


def test_stats_actual_time_charts_and_streaks_use_local_calendar(
    app_bundle, mutation_headers
):
    first = start_session(
        app_bundle, mutation_headers, key="start:stats:day1", duration=10
    )
    finish_after(app_bundle, mutation_headers, first, 5, "complete:stats:day1")
    app_bundle.clock.advance(days=1)
    second = start_session(
        app_bundle, mutation_headers, key="start:stats:day2", duration=10
    )
    finish_after(app_bundle, mutation_headers, second, 5, "complete:stats:day2")
    app_bundle.clock.advance(days=2)
    third = start_session(
        app_bundle, mutation_headers, key="start:stats:day4", duration=10
    )
    finish_after(app_bundle, mutation_headers, third, 5, "complete:stats:day4")

    stats = app_bundle.client.get("/api/v1/stats").json()
    assert stats["sessions_this_week"] == 3
    assert stats["sessions_this_month"] == 3
    assert stats["total_listened_sec"] == 15
    assert stats["total_minutes_today"] == 0.08
    assert stats["current_streak_days"] == 1
    assert stats["longest_streak_days"] == 2
    assert len(stats["minutes_by_day"]) == 7
    assert len(stats["sessions_by_week"]) == 8
    assert [point["completion_percent"] for point in stats["completion_over_time"]] == [
        50,
        50,
        50,
    ]


def test_timezone_boundary_groups_evening_session_on_local_day(
    app_bundle, mutation_headers
):
    # 01:00 UTC on July 7 is still July 6 in America/New_York.
    app_bundle.clock.current = datetime(2026, 7, 7, 1, 0, tzinfo=timezone.utc)
    session = start_session(
        app_bundle, mutation_headers, key="start:timezone:0001", duration=10
    )
    finish_after(app_bundle, mutation_headers, session, 5, "complete:timezone:1")
    stats = app_bundle.client.get("/api/v1/stats").json()
    assert stats["sessions_today"] == 1
    assert stats["minutes_by_day"][-1]["date"] == "2026-07-06"

    filtered = app_bundle.client.get(
        "/api/v1/sessions?date_from=2026-07-06&date_to=2026-07-06"
    ).json()
    assert filtered["total"] == 1


def test_history_filters_pagination_detail_soft_delete_and_exports(
    app_bundle, mutation_headers
):
    completed = start_session(
        app_bundle, mutation_headers, key="start:history:complete", meditation_id=1
    )
    finish_after(
        app_bundle,
        mutation_headers,
        completed,
        2,
        "complete:history:0001",
    )
    stopped = start_session(
        app_bundle,
        mutation_headers,
        key="start:history:stopped",
        meditation_id=2,
        sound_id=None,
    )
    app_bundle.clock.advance(seconds=3)
    app_bundle.client.post(
        f"/api/v1/sessions/{stopped['session_uuid']}/stop",
        headers=mutation_headers,
        json={"event_id": "stop:history:0001"},
    )
    active = start_session(
        app_bundle, mutation_headers, key="start:history:active", meditation_id=1
    )

    page = app_bundle.client.get("/api/v1/sessions?page=1&page_size=2").json()
    assert page["total"] == 3
    assert page["pages"] == 2
    assert len(page["items"]) == 2
    assert page["items"][0]["session_uuid"] == active["session_uuid"]

    filtered = app_bundle.client.get(
        "/api/v1/sessions?status=completed&meditation_id=1"
    ).json()
    assert filtered["total"] == 1
    detail = app_bundle.client.get(f"/api/v1/sessions/{completed['session_uuid']}")
    assert detail.status_code == 200
    assert detail.json()["meditation_name"] == "Calm & Relax"

    deleted = app_bundle.client.delete(
        f"/api/v1/sessions/{completed['session_uuid']}", headers=mutation_headers
    )
    assert deleted.json() == {"deleted": 1}
    assert (
        app_bundle.client.get(
            f"/api/v1/sessions/{completed['session_uuid']}"
        ).status_code
        == 404
    )

    exported_json = app_bundle.client.get("/api/v1/export.json")
    assert exported_json.status_code == 200
    assert exported_json.headers["content-disposition"].endswith(
        '"meditation-history.json"'
    )
    exported_uuids = {item["session_uuid"] for item in exported_json.json()["sessions"]}
    assert completed["session_uuid"] not in exported_uuids
    assert stopped["session_uuid"] in exported_uuids

    exported_csv = app_bundle.client.get("/api/v1/export.csv")
    assert exported_csv.status_code == 200
    assert "session_uuid,meditation_name" in exported_csv.text
    assert completed["session_uuid"] not in exported_csv.text

    reconciliations = len(app_bundle.publisher.reconciliation_calls)
    cleared = app_bundle.client.delete("/api/v1/sessions", headers=mutation_headers)
    assert cleared.json() == {"deleted": 1}
    assert len(app_bundle.publisher.reconciliation_calls) == reconciliations + 1
    refreshed = app_bundle.publisher.reconciliation_calls[-1]
    assert refreshed["current_session"]["session_uuid"] == active["session_uuid"]
    assert refreshed["last_session"] is None
    remaining = app_bundle.client.get("/api/v1/sessions").json()
    assert remaining["total"] == 1
    assert remaining["items"][0]["session_uuid"] == active["session_uuid"]

    protected = app_bundle.client.delete(
        f"/api/v1/sessions/{active['session_uuid']}", headers=mutation_headers
    )
    assert protected.status_code == 409


def test_diagnostics_are_useful_and_exclude_sensitive_values(app_bundle):
    diagnostics = app_bundle.client.get("/api/v1/diagnostics")
    assert diagnostics.status_code == 200
    data = diagnostics.json()
    assert data["add_on_version"] == "test-version"
    assert data["schema_version"] == 2
    assert data["counts"]["meditations"] == 5
    assert data["counts"]["sounds"] == 5
    assert data["counts"]["sessions"] == 0
    assert data["database_size_bytes"] > 0
    assert "token" not in diagnostics.text.lower()
    assert str(app_bundle.database_path) not in diagnostics.text
