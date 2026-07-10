"""SQLite connection management, forward-only migrations, and seed data."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, Sequence, Tuple


SCHEMA_VERSION = 2


MIGRATIONS: Sequence[Tuple[int, str]] = (
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS meditations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            default_duration_sec INTEGER NOT NULL CHECK(default_duration_sec BETWEEN 60 AND 7200),
            guidance_audio_path TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sounds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            category TEXT NOT NULL,
            default_volume REAL NOT NULL CHECK(default_volume BETWEEN 0 AND 1),
            loop_enabled INTEGER NOT NULL DEFAULT 1 CHECK(loop_enabled IN (0, 1)),
            license_name TEXT NOT NULL,
            attribution TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS user_settings (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            default_meditation_id INTEGER NOT NULL,
            default_duration_sec INTEGER NOT NULL CHECK(default_duration_sec BETWEEN 60 AND 7200),
            end_chime_enabled INTEGER NOT NULL CHECK(end_chime_enabled IN (0, 1)),
            chime_volume REAL NOT NULL CHECK(chime_volume BETWEEN 0 AND 1),
            remember_last_meditation INTEGER NOT NULL CHECK(remember_last_meditation IN (0, 1)),
            remember_last_sound INTEGER NOT NULL CHECK(remember_last_sound IN (0, 1)),
            auto_resume_interrupted INTEGER NOT NULL CHECK(auto_resume_interrupted IN (0, 1)),
            breathing_animation_enabled INTEGER NOT NULL CHECK(breathing_animation_enabled IN (0, 1)),
            inhale_sec INTEGER NOT NULL CHECK(inhale_sec BETWEEN 1 AND 20),
            hold_sec INTEGER NOT NULL CHECK(hold_sec BETWEEN 0 AND 20),
            exhale_sec INTEGER NOT NULL CHECK(exhale_sec BETWEEN 1 AND 20),
            pause_sec INTEGER NOT NULL CHECK(pause_sec BETWEEN 0 AND 20),
            start_breathing_with_session INTEGER NOT NULL CHECK(start_breathing_with_session IN (0, 1)),
            breathing_cue_sound_enabled INTEGER NOT NULL CHECK(breathing_cue_sound_enabled IN (0, 1)),
            reduced_motion_override TEXT NOT NULL CHECK(reduced_motion_override IN ('system', 'reduce', 'allow')),
            default_sound_id INTEGER,
            sound_volume REAL NOT NULL CHECK(sound_volume BETWEEN 0 AND 1),
            voice_volume REAL NOT NULL CHECK(voice_volume BETWEEN 0 AND 1),
            fade_in_sec INTEGER NOT NULL CHECK(fade_in_sec BETWEEN 0 AND 30),
            fade_out_sec INTEGER NOT NULL CHECK(fade_out_sec BETWEEN 0 AND 30),
            retention_days INTEGER NOT NULL CHECK(retention_days BETWEEN 0 AND 3650),
            home_assistant_entities_enabled INTEGER NOT NULL CHECK(home_assistant_entities_enabled IN (0, 1)),
            entity_update_interval_sec INTEGER NOT NULL CHECK(entity_update_interval_sec BETWEEN 10 AND 3600),
            fire_home_assistant_events INTEGER NOT NULL CHECK(fire_home_assistant_events IN (0, 1)),
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS meditation_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_uuid TEXT NOT NULL UNIQUE,
            start_idempotency_key TEXT NOT NULL UNIQUE,
            meditation_id INTEGER NOT NULL,
            sound_id INTEGER,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            planned_duration_sec INTEGER NOT NULL CHECK(planned_duration_sec BETWEEN 1 AND 14400),
            listened_duration_sec REAL NOT NULL DEFAULT 0 CHECK(listened_duration_sec >= 0),
            paused_duration_sec REAL NOT NULL DEFAULT 0 CHECK(paused_duration_sec >= 0),
            completion_percent REAL NOT NULL DEFAULT 0 CHECK(completion_percent BETWEEN 0 AND 100),
            completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0, 1)),
            status TEXT NOT NULL CHECK(status IN ('in_progress', 'completed', 'stopped_early', 'interrupted')),
            is_playing INTEGER NOT NULL DEFAULT 1 CHECK(is_playing IN (0, 1)),
            last_heartbeat_at TEXT NOT NULL,
            last_accounted_at TEXT NOT NULL,
            paused_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS session_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            event_type TEXT NOT NULL CHECK(event_type IN (
                'started', 'heartbeat', 'paused', 'resumed', 'completed', 'stopped',
                'interrupted', 'breathing_started', 'breathing_paused', 'breathing_phase'
            )),
            occurred_at TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            idempotency_key TEXT,
            UNIQUE(session_id, idempotency_key)
        );
        """,
    ),
    (
        2,
        """
        CREATE INDEX IF NOT EXISTS idx_sessions_started_at
            ON meditation_sessions(started_at DESC);
        CREATE INDEX IF NOT EXISTS idx_sessions_status
            ON meditation_sessions(status);
        CREATE INDEX IF NOT EXISTS idx_sessions_meditation
            ON meditation_sessions(meditation_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_deleted
            ON meditation_sessions(deleted_at);
        CREATE INDEX IF NOT EXISTS idx_events_session_time
            ON session_events(session_id, occurred_at);

        CREATE TRIGGER IF NOT EXISTS trg_settings_meditation_insert
        BEFORE INSERT ON user_settings
        WHEN NOT EXISTS (SELECT 1 FROM meditations WHERE id=NEW.default_meditation_id)
        BEGIN
            SELECT RAISE(ABORT, 'invalid default meditation');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_settings_meditation_update
        BEFORE UPDATE OF default_meditation_id ON user_settings
        WHEN NOT EXISTS (SELECT 1 FROM meditations WHERE id=NEW.default_meditation_id)
        BEGIN
            SELECT RAISE(ABORT, 'invalid default meditation');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_settings_sound_insert
        BEFORE INSERT ON user_settings
        WHEN NEW.default_sound_id IS NOT NULL
         AND NOT EXISTS (SELECT 1 FROM sounds WHERE id=NEW.default_sound_id)
        BEGIN
            SELECT RAISE(ABORT, 'invalid default sound');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_sessions_refs_insert
        BEFORE INSERT ON meditation_sessions
        WHEN NOT EXISTS (SELECT 1 FROM meditations WHERE id=NEW.meditation_id)
          OR (NEW.sound_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sounds WHERE id=NEW.sound_id))
        BEGIN
            SELECT RAISE(ABORT, 'invalid session reference');
        END;
        CREATE TRIGGER IF NOT EXISTS trg_events_session_insert
        BEFORE INSERT ON session_events
        WHEN NOT EXISTS (SELECT 1 FROM meditation_sessions WHERE id=NEW.session_id)
        BEGIN
            SELECT RAISE(ABORT, 'invalid event session');
        END;
        """,
    ),
)


MEDITATION_SEEDS: Sequence[Tuple[str, str, str, str, int, str]] = (
    (
        "calm-relax",
        "Calm & Relax",
        "Relax your mind and body with gentle guided breathing.",
        "relaxation",
        600,
        "guidance/calm_relax.wav",
    ),
    (
        "deep-sleep",
        "Deep Sleep",
        "Settle the body and prepare for restful sleep.",
        "sleep",
        900,
        "guidance/deep_sleep.wav",
    ),
    (
        "focus-clarity",
        "Focus & Clarity",
        "Return attention to the present with a clear, steady focus.",
        "focus",
        600,
        "guidance/focus_clarity.wav",
    ),
    (
        "stress-relief",
        "Stress Relief",
        "Release physical tension and create space around stressful thoughts.",
        "relaxation",
        900,
        "guidance/stress_relief.wav",
    ),
    (
        "body-scan",
        "Body Scan",
        "Move mindful attention gradually through the body.",
        "mindfulness",
        1200,
        "guidance/body_scan.wav",
    ),
)


SOUND_SEEDS: Sequence[Tuple[str, str, str, str, float, str]] = (
    (
        "gentle-rain",
        "Gentle Rain",
        "ambient/gentle_rain.wav",
        "nature",
        0.70,
        "Generated by scripts/generate_audio.py; no attribution required.",
    ),
    (
        "ocean-waves",
        "Ocean Waves",
        "ambient/ocean_waves.wav",
        "nature",
        0.70,
        "Generated by scripts/generate_audio.py; no attribution required.",
    ),
    (
        "night-ambience",
        "Night Ambience",
        "ambient/night_ambience.wav",
        "ambient",
        0.60,
        "Generated by scripts/generate_audio.py; no attribution required.",
    ),
    (
        "forest",
        "Forest",
        "ambient/forest.wav",
        "nature",
        0.70,
        "Generated by scripts/generate_audio.py; no attribution required.",
    ),
    (
        "soft-brown-noise",
        "Soft Brown Noise",
        "ambient/soft_brown_noise.wav",
        "ambient",
        0.60,
        "Generated by scripts/generate_audio.py; no attribution required.",
    ),
)


class Database:
    """Small SQLite gateway with deterministic migrations.

    A fresh connection is used for each transaction.  WAL and a busy timeout
    make concurrent heartbeat and read requests safe without a global shared
    connection.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self._init_lock = threading.RLock()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.path), timeout=10, isolation_level=None, check_same_thread=False
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self, now: str) -> None:
        with self._init_lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.transaction(immediate=True) as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version INTEGER PRIMARY KEY,
                        applied_at TEXT NOT NULL
                    )
                    """
                )
                applied = {
                    row["version"]
                    for row in connection.execute(
                        "SELECT version FROM schema_migrations"
                    ).fetchall()
                }
                for version, sql in MIGRATIONS:
                    if version in applied:
                        continue
                    self._execute_script(connection, sql)
                    connection.execute(
                        "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                        (version, now),
                    )
                self._seed(connection, now)

    @staticmethod
    def _execute_script(connection: sqlite3.Connection, sql: str) -> None:
        """Execute a script without sqlite3.executescript's implicit commit.

        ``sqlite3.complete_statement`` correctly keeps trigger bodies together,
        so every migration remains inside the surrounding transaction and rolls
        back as a unit on failure.
        """
        statement = ""
        for line in sql.splitlines():
            statement += line + "\n"
            if sqlite3.complete_statement(statement):
                if statement.strip():
                    connection.execute(statement)
                statement = ""
        if statement.strip():
            raise sqlite3.OperationalError("Incomplete migration statement")

    @staticmethod
    def _seed(connection: sqlite3.Connection, now: str) -> None:
        for slug, name, description, category, duration, audio_path in MEDITATION_SEEDS:
            connection.execute(
                """
                INSERT INTO meditations(
                    slug, name, description, category, default_duration_sec,
                    guidance_audio_path, enabled, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    name=excluded.name,
                    description=excluded.description,
                    category=excluded.category,
                    default_duration_sec=excluded.default_duration_sec,
                    guidance_audio_path=excluded.guidance_audio_path,
                    updated_at=excluded.updated_at
                """,
                (slug, name, description, category, duration, audio_path, now, now),
            )
        for slug, name, file_path, category, volume, attribution in SOUND_SEEDS:
            connection.execute(
                """
                INSERT INTO sounds(
                    slug, name, file_path, category, default_volume, loop_enabled,
                    license_name, attribution, enabled, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, 'CC0-1.0', ?, 1, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    name=excluded.name,
                    file_path=excluded.file_path,
                    category=excluded.category,
                    default_volume=excluded.default_volume,
                    license_name=excluded.license_name,
                    attribution=excluded.attribution,
                    updated_at=excluded.updated_at
                """,
                (slug, name, file_path, category, volume, attribution, now, now),
            )
        connection.execute(
            """
            INSERT OR IGNORE INTO user_settings(
                id, default_meditation_id, default_duration_sec,
                end_chime_enabled, chime_volume, remember_last_meditation,
                remember_last_sound, auto_resume_interrupted,
                breathing_animation_enabled, inhale_sec, hold_sec, exhale_sec,
                pause_sec, start_breathing_with_session, breathing_cue_sound_enabled,
                reduced_motion_override, default_sound_id, sound_volume,
                voice_volume, fade_in_sec, fade_out_sec, retention_days,
                home_assistant_entities_enabled, entity_update_interval_sec,
                fire_home_assistant_events, updated_at
            ) VALUES (
                1,
                (SELECT id FROM meditations WHERE slug='calm-relax'),
                300, 1, 0.70, 1, 1, 0, 1, 4, 0, 6, 0, 1, 0,
                'system',
                (SELECT id FROM sounds WHERE slug='gentle-rain'),
                0.70, 0.90, 2, 2, 0, 1, 30, 1, ?
            )
            """,
            (now,),
        )

    def schema_version(self) -> int:
        with self.transaction() as connection:
            row = connection.execute(
                "SELECT COALESCE(MAX(version), 0) AS version FROM schema_migrations"
            ).fetchone()
            return int(row["version"])

    def table_counts(self) -> Dict[str, int]:
        with self.transaction() as connection:
            meditation_count = int(
                connection.execute(
                    "SELECT COUNT(*) AS count FROM meditations"
                ).fetchone()["count"]
            )
            sound_count = int(
                connection.execute("SELECT COUNT(*) AS count FROM sounds").fetchone()[
                    "count"
                ]
            )
            session_count = int(
                connection.execute(
                    "SELECT COUNT(*) AS count FROM meditation_sessions WHERE deleted_at IS NULL"
                ).fetchone()["count"]
            )
        return {
            "meditations": meditation_count,
            "sounds": sound_count,
            "meditation_sessions": session_count,
            "sessions": session_count,
        }

    def integrity_check(self) -> bool:
        with self.transaction() as connection:
            row = connection.execute("PRAGMA quick_check").fetchone()
            return bool(row and row[0] == "ok")

    def rows(self, query: str, params: Sequence[object] = ()) -> List[sqlite3.Row]:
        with self.transaction() as connection:
            return list(connection.execute(query, params).fetchall())
