from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.database import Database
from app.database.core import SCHEMA_VERSION
from app.services.time_utils import utc_string


def test_database_initialization_seeds_and_is_idempotent(app_bundle):
    database = app_bundle.app.state.database
    assert database.schema_version() == SCHEMA_VERSION
    counts = database.table_counts()
    assert counts["meditations"] == 5
    assert counts["sounds"] == 5
    assert counts["sessions"] == 0

    database.initialize(utc_string(datetime.now(timezone.utc)))
    assert database.table_counts()["meditations"] == 5
    assert database.integrity_check() is True


def test_missing_migration_is_applied_without_recreating_data(tmp_path: Path):
    path = tmp_path / "migration.db"
    database = Database(path)
    now = utc_string(datetime.now(timezone.utc))
    database.initialize(now)
    with database.transaction(immediate=True) as connection:
        connection.execute("UPDATE user_settings SET inhale_sec=9 WHERE id=1")
        connection.execute("DELETE FROM schema_migrations WHERE version=2")
        connection.execute("DROP INDEX idx_events_session_time")
    database.initialize(now)

    assert database.schema_version() == 2
    with database.transaction() as connection:
        index = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_events_session_time'"
        ).fetchone()
        inhale = connection.execute(
            "SELECT inhale_sec FROM user_settings WHERE id=1"
        ).fetchone()["inhale_sec"]
    assert index is not None
    assert inhale == 9


def test_relational_trigger_rejects_invalid_session_reference(app_bundle):
    database = app_bundle.app.state.database
    with pytest.raises(Exception, match="invalid session reference"):
        with database.transaction(immediate=True) as connection:
            connection.execute(
                """
                INSERT INTO meditation_sessions(
                    session_uuid, start_idempotency_key, meditation_id, started_at,
                    planned_duration_sec, status, is_playing, last_heartbeat_at,
                    last_accounted_at, created_at, updated_at
                ) VALUES (
                    '00000000-0000-4000-8000-000000000001', 'invalid:reference',
                    9999, '2026-07-06T14:00:00.000Z', 60, 'in_progress', 1,
                    '2026-07-06T14:00:00.000Z', '2026-07-06T14:00:00.000Z',
                    '2026-07-06T14:00:00.000Z', '2026-07-06T14:00:00.000Z'
                )
                """
            )


def test_migration_script_failure_rolls_back_as_a_unit(tmp_path: Path):
    database = Database(tmp_path / "atomic.db")
    database.path.parent.mkdir(parents=True, exist_ok=True)
    with pytest.raises(Exception):
        with database.transaction(immediate=True) as connection:
            database._execute_script(
                connection,
                "CREATE TABLE should_rollback(id INTEGER);\nTHIS IS NOT SQL;",
            )
    with database.transaction() as connection:
        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='should_rollback'"
        ).fetchone()
    assert table is None
