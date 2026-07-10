"""Server-authoritative meditation session lifecycle and statistics."""

from __future__ import annotations

import json
import math
import sqlite3
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..database import Database
from ..models.schemas import LifecycleRequest, SessionStartRequest
from .errors import ConflictError, NotFoundError
from .time_utils import parse_utc, utc_now, utc_string


SESSION_SELECT = """
    SELECT s.session_uuid, s.meditation_id, m.name AS meditation_name,
           s.sound_id, snd.name AS sound_name, s.started_at, s.ended_at,
           s.planned_duration_sec, s.listened_duration_sec,
           s.paused_duration_sec, s.completion_percent, s.completed,
           s.status, s.is_playing, s.last_heartbeat_at, s.last_accounted_at,
           s.paused_at, s.created_at, s.updated_at, s.deleted_at, s.id
      FROM meditation_sessions s
      JOIN meditations m ON m.id=s.meditation_id
 LEFT JOIN sounds snd ON snd.id=s.sound_id
"""


class SessionService:
    def __init__(
        self,
        database: Database,
        heartbeat_timeout_sec: int = 45,
        heartbeat_cap_sec: int = 30,
        now_provider: Callable[[], datetime] = utc_now,
        timezone_name: str = "UTC",
    ):
        self.database = database
        self.heartbeat_timeout_sec = heartbeat_timeout_sec
        self.heartbeat_cap_sec = heartbeat_cap_sec
        self.paused_timeout_sec = max(3600, heartbeat_timeout_sec * 20)
        self.now_provider = now_provider
        try:
            self.timezone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError:
            self.timezone = timezone.utc

    @staticmethod
    def _serialize(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "session_uuid": row["session_uuid"],
            "meditation_id": int(row["meditation_id"]),
            "meditation_name": row["meditation_name"],
            "sound_id": int(row["sound_id"]) if row["sound_id"] is not None else None,
            "sound_name": row["sound_name"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "planned_duration_sec": int(row["planned_duration_sec"]),
            "listened_duration_sec": round(float(row["listened_duration_sec"]), 3),
            "paused_duration_sec": round(float(row["paused_duration_sec"]), 3),
            "completion_percent": round(float(row["completion_percent"]), 2),
            "completed": bool(row["completed"]),
            "status": row["status"],
            "is_playing": bool(row["is_playing"]),
            "last_heartbeat_at": row["last_heartbeat_at"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "deleted_at": row["deleted_at"],
        }

    @staticmethod
    def _completion(listened: float, planned: int) -> float:
        return round(min(100.0, max(0.0, listened / planned * 100.0)), 2)

    @staticmethod
    def _joined_row(connection: sqlite3.Connection, session_uuid: str) -> sqlite3.Row:
        row = connection.execute(
            SESSION_SELECT + " WHERE s.session_uuid=?", (session_uuid,)
        ).fetchone()
        if row is None or row["deleted_at"] is not None:
            raise NotFoundError("Session not found")
        return row

    @staticmethod
    def _event_exists(
        connection: sqlite3.Connection, session_id: int, event_id: str
    ) -> bool:
        return (
            connection.execute(
                "SELECT 1 FROM session_events WHERE session_id=? AND idempotency_key=?",
                (session_id, event_id),
            ).fetchone()
            is not None
        )

    @staticmethod
    def _insert_event(
        connection: sqlite3.Connection,
        session_id: int,
        event_type: str,
        occurred_at: str,
        event_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        connection.execute(
            """
            INSERT OR IGNORE INTO session_events(
                session_id, event_type, occurred_at, metadata_json, idempotency_key
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                session_id,
                event_type,
                occurred_at,
                json.dumps(metadata or {}, separators=(",", ":"), sort_keys=True),
                event_id,
            ),
        )

    def _account_active(self, row: sqlite3.Row, now: datetime) -> float:
        listened = float(row["listened_duration_sec"])
        if not bool(row["is_playing"]):
            return listened
        elapsed = max(0.0, (now - parse_utc(row["last_accounted_at"])).total_seconds())
        credited = min(elapsed, float(self.heartbeat_cap_sec))
        return min(float(row["planned_duration_sec"]), listened + credited)

    def start_with_result(
        self, request: SessionStartRequest
    ) -> Tuple[Dict[str, Any], bool]:
        self.recover_interrupted()
        now_dt = self.now_provider()
        now = utc_string(now_dt)
        session_uuid = request.session_uuid or str(uuid.uuid4())
        with self.database.transaction(immediate=True) as connection:
            existing = connection.execute(
                SESSION_SELECT + " WHERE s.start_idempotency_key=?",
                (request.idempotency_key,),
            ).fetchone()
            if existing is not None:
                return self._serialize(existing), False
            uuid_row = connection.execute(
                SESSION_SELECT + " WHERE s.session_uuid=?", (session_uuid,)
            ).fetchone()
            if uuid_row is not None:
                raise ConflictError("The session UUID is already in use")
            active = connection.execute(
                SESSION_SELECT
                + " WHERE s.status='in_progress' AND s.deleted_at IS NULL"
                + " ORDER BY s.id DESC LIMIT 1"
            ).fetchone()
            if active is not None:
                same_session = (
                    int(active["meditation_id"]) == request.meditation_id
                    and active["sound_id"] == request.sound_id
                    and int(active["planned_duration_sec"])
                    == request.planned_duration_sec
                )
                if same_session:
                    return self._serialize(active), False
                raise ConflictError(
                    "Another meditation session is active; stop it before starting a new one"
                )
            meditation = connection.execute(
                "SELECT id FROM meditations WHERE id=? AND enabled=1",
                (request.meditation_id,),
            ).fetchone()
            if meditation is None:
                raise NotFoundError("The selected meditation does not exist")
            if request.sound_id is not None:
                sound = connection.execute(
                    "SELECT id FROM sounds WHERE id=? AND enabled=1",
                    (request.sound_id,),
                ).fetchone()
                if sound is None:
                    raise NotFoundError("The selected sound does not exist")
            cursor = connection.execute(
                """
                INSERT INTO meditation_sessions(
                    session_uuid, start_idempotency_key, meditation_id, sound_id,
                    started_at, planned_duration_sec, listened_duration_sec,
                    paused_duration_sec, completion_percent, completed, status,
                    is_playing, last_heartbeat_at, last_accounted_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0, 0, 'in_progress', 1, ?, ?, ?, ?)
                """,
                (
                    session_uuid,
                    request.idempotency_key,
                    request.meditation_id,
                    request.sound_id,
                    now,
                    request.planned_duration_sec,
                    now,
                    now,
                    now,
                    now,
                ),
            )
            self._insert_event(
                connection,
                int(cursor.lastrowid),
                "started",
                now,
                request.idempotency_key,
            )
            row = self._joined_row(connection, session_uuid)
        return self._serialize(row), True

    def start(self, request: SessionStartRequest) -> Dict[str, Any]:
        session, _ = self.start_with_result(request)
        return session

    def lifecycle_with_result(
        self, session_uuid: str, action: str, request: LifecycleRequest
    ) -> Tuple[Dict[str, Any], bool]:
        if action not in {"heartbeat", "pause", "resume", "stop", "complete"}:
            raise ValueError("Unsupported lifecycle action")
        self.recover_interrupted()
        now_dt = self.now_provider()
        now = utc_string(now_dt)
        with self.database.transaction(immediate=True) as connection:
            row = self._joined_row(connection, session_uuid)
            session_id = int(row["id"])
            if self._event_exists(connection, session_id, request.event_id):
                return self._serialize(row), False
            if row["status"] != "in_progress":
                return self._serialize(row), False
            if action == "pause" and not bool(row["is_playing"]):
                return self._serialize(row), False
            if action == "resume" and bool(row["is_playing"]):
                return self._serialize(row), False

            listened = self._account_active(row, now_dt)
            completion = self._completion(listened, int(row["planned_duration_sec"]))
            metadata: Dict[str, Any] = {}
            if request.listened_position_sec is not None:
                # Useful only as a sanitized diagnostic hint. The server never
                # treats this browser value as authoritative listening time.
                metadata["client_position_sec"] = round(
                    min(
                        float(request.listened_position_sec),
                        float(row["planned_duration_sec"]),
                    ),
                    3,
                )

            if action == "heartbeat":
                connection.execute(
                    """
                    UPDATE meditation_sessions
                       SET listened_duration_sec=?, completion_percent=?,
                           last_heartbeat_at=?, last_accounted_at=?, updated_at=?
                     WHERE id=?
                    """,
                    (listened, completion, now, now, now, session_id),
                )
                event_type = "heartbeat"
            elif action == "pause":
                if bool(row["is_playing"]):
                    connection.execute(
                        """
                        UPDATE meditation_sessions
                           SET listened_duration_sec=?, completion_percent=?,
                               is_playing=0, paused_at=?, last_heartbeat_at=?,
                               last_accounted_at=?, updated_at=?
                         WHERE id=?
                        """,
                        (listened, completion, now, now, now, now, session_id),
                    )
                else:
                    connection.execute(
                        "UPDATE meditation_sessions SET last_heartbeat_at=?, updated_at=? WHERE id=?",
                        (now, now, session_id),
                    )
                event_type = "paused"
            elif action == "resume":
                paused_duration = float(row["paused_duration_sec"])
                if not bool(row["is_playing"]):
                    paused_at = (
                        parse_utc(row["paused_at"]) if row["paused_at"] else now_dt
                    )
                    paused_duration += max(0.0, (now_dt - paused_at).total_seconds())
                    connection.execute(
                        """
                        UPDATE meditation_sessions
                           SET paused_duration_sec=?, is_playing=1, paused_at=NULL,
                               last_heartbeat_at=?, last_accounted_at=?, updated_at=?
                         WHERE id=?
                        """,
                        (paused_duration, now, now, now, session_id),
                    )
                else:
                    connection.execute(
                        "UPDATE meditation_sessions SET last_heartbeat_at=?, updated_at=? WHERE id=?",
                        (now, now, session_id),
                    )
                event_type = "resumed"
            else:
                paused_duration = float(row["paused_duration_sec"])
                if not bool(row["is_playing"]) and row["paused_at"]:
                    paused_duration += max(
                        0.0, (now_dt - parse_utc(row["paused_at"])).total_seconds()
                    )
                status = "completed" if action == "complete" else "stopped_early"
                completed = 1 if action == "complete" else 0
                connection.execute(
                    """
                    UPDATE meditation_sessions
                       SET ended_at=?, listened_duration_sec=?, paused_duration_sec=?,
                           completion_percent=?, completed=?, status=?, is_playing=0,
                           paused_at=NULL, last_heartbeat_at=?, last_accounted_at=?,
                           updated_at=?
                     WHERE id=?
                    """,
                    (
                        now,
                        listened,
                        paused_duration,
                        completion,
                        completed,
                        status,
                        now,
                        now,
                        now,
                        session_id,
                    ),
                )
                event_type = "completed" if action == "complete" else "stopped"

            self._insert_event(
                connection, session_id, event_type, now, request.event_id, metadata
            )
            updated = self._joined_row(connection, session_uuid)
        return self._serialize(updated), True

    def lifecycle(
        self, session_uuid: str, action: str, request: LifecycleRequest
    ) -> Dict[str, Any]:
        session, _ = self.lifecycle_with_result(session_uuid, action, request)
        return session

    def breathing_event(
        self,
        session_uuid: str,
        event_id: str,
        active: bool,
        phase: Optional[str],
    ) -> Dict[str, Any]:
        now = utc_string(self.now_provider())
        with self.database.transaction(immediate=True) as connection:
            row = self._joined_row(connection, session_uuid)
            if row["status"] != "in_progress":
                return self._serialize(row)
            previous = connection.execute(
                """
                SELECT event_type FROM session_events
                 WHERE session_id=?
                   AND event_type IN ('breathing_started', 'breathing_paused', 'breathing_phase')
                 ORDER BY id DESC LIMIT 1
                """,
                (row["id"],),
            ).fetchone()
            if not active or phase == "idle":
                event_type = "breathing_paused"
            elif previous is None or previous["event_type"] == "breathing_paused":
                event_type = "breathing_started"
            else:
                event_type = "breathing_phase"
            self._insert_event(
                connection,
                int(row["id"]),
                event_type,
                now,
                event_id,
                {"active": active, "phase": phase},
            )
        return self.get(session_uuid)

    def recover_interrupted_details(self) -> List[Dict[str, Any]]:
        now_dt = self.now_provider()
        cutoff = now_dt - timedelta(seconds=self.heartbeat_timeout_sec)
        paused_cutoff = now_dt - timedelta(seconds=self.paused_timeout_sec)
        recovered: List[Dict[str, Any]] = []
        with self.database.transaction(immediate=True) as connection:
            recovery_query = (
                SESSION_SELECT
                + """ WHERE s.status='in_progress' AND s.deleted_at IS NULL
                      AND ((s.is_playing=1 AND s.last_heartbeat_at < ?)
                        OR (s.is_playing=0 AND s.last_heartbeat_at < ?))"""
            )
            rows = connection.execute(
                recovery_query,
                (utc_string(cutoff), utc_string(paused_cutoff)),
            ).fetchall()
            for row in rows:
                last_heartbeat = parse_utc(row["last_heartbeat_at"])
                listened = float(row["listened_duration_sec"])
                # A heartbeat proves playback only up to its own timestamp. No
                # unacknowledged time after the final heartbeat is credited.
                if bool(row["is_playing"]):
                    proven_delta = max(
                        0.0,
                        (
                            last_heartbeat - parse_utc(row["last_accounted_at"])
                        ).total_seconds(),
                    )
                    listened = min(
                        float(row["planned_duration_sec"]),
                        listened + min(proven_delta, float(self.heartbeat_cap_sec)),
                    )
                paused_duration = float(row["paused_duration_sec"])
                if not bool(row["is_playing"]) and row["paused_at"]:
                    paused_duration += max(
                        0.0,
                        (last_heartbeat - parse_utc(row["paused_at"])).total_seconds(),
                    )
                completion = self._completion(
                    listened, int(row["planned_duration_sec"])
                )
                connection.execute(
                    """
                    UPDATE meditation_sessions
                       SET ended_at=?, listened_duration_sec=?, paused_duration_sec=?,
                           completion_percent=?, completed=0, status='interrupted',
                           is_playing=0, paused_at=NULL, updated_at=?
                     WHERE id=?
                    """,
                    (
                        row["last_heartbeat_at"],
                        listened,
                        paused_duration,
                        completion,
                        utc_string(now_dt),
                        row["id"],
                    ),
                )
                self._insert_event(
                    connection,
                    int(row["id"]),
                    "interrupted",
                    row["last_heartbeat_at"],
                    "system:interrupted:" + row["session_uuid"],
                    {"reason": "heartbeat_timeout"},
                )
                recovered.append(
                    self._serialize(self._joined_row(connection, row["session_uuid"]))
                )
        return recovered

    def recover_interrupted(self) -> int:
        return len(self.recover_interrupted_details())

    def get(self, session_uuid: str) -> Dict[str, Any]:
        self.recover_interrupted()
        with self.database.transaction() as connection:
            return self._serialize(self._joined_row(connection, session_uuid))

    def list(
        self,
        page: int,
        page_size: int,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        meditation_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.recover_interrupted()
        filters = ["s.deleted_at IS NULL"]
        params: List[Any] = []
        if date_from is not None:
            filters.append("s.started_at >= ?")
            params.append(
                utc_string(datetime.combine(date_from, time.min, tzinfo=self.timezone))
            )
        if date_to is not None:
            filters.append("s.started_at < ?")
            params.append(
                utc_string(
                    datetime.combine(
                        date_to + timedelta(days=1), time.min, tzinfo=self.timezone
                    )
                )
            )
        if meditation_id is not None:
            filters.append("s.meditation_id = ?")
            params.append(meditation_id)
        if status is not None:
            filters.append("s.status = ?")
            params.append(status)
        where = " WHERE " + " AND ".join(filters)
        offset = (page - 1) * page_size
        # ``where`` is assembled only from the closed clause list above.
        count_query = (
            "SELECT COUNT(*) AS count FROM meditation_sessions s" + where  # nosec B608
        )
        page_query = (
            SESSION_SELECT
            + where
            + " ORDER BY s.started_at DESC, s.id DESC LIMIT ? OFFSET ?"
        )
        with self.database.transaction() as connection:
            total = int(connection.execute(count_query, params).fetchone()["count"])
            rows = connection.execute(
                page_query,
                params + [page_size, offset],
            ).fetchall()
        return {
            "items": [self._serialize(row) for row in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": math.ceil(total / page_size) if total else 0,
        }

    def all_sessions(self) -> List[Dict[str, Any]]:
        self.recover_interrupted()
        with self.database.transaction() as connection:
            rows = connection.execute(
                SESSION_SELECT
                + " WHERE s.deleted_at IS NULL ORDER BY s.started_at DESC, s.id DESC"
            ).fetchall()
        return [self._serialize(row) for row in rows]

    def delete(self, session_uuid: str) -> int:
        now = utc_string(self.now_provider())
        with self.database.transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT id, deleted_at, status FROM meditation_sessions WHERE session_uuid=?",
                (session_uuid,),
            ).fetchone()
            if row is None:
                raise NotFoundError("Session not found")
            if row["deleted_at"] is not None:
                return 0
            if row["status"] == "in_progress":
                raise ConflictError("Stop the active session before deleting it")
            connection.execute(
                "UPDATE meditation_sessions SET deleted_at=?, is_playing=0, updated_at=? WHERE id=?",
                (now, now, row["id"]),
            )
        return 1

    def delete_all(self) -> int:
        now = utc_string(self.now_provider())
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                """
                UPDATE meditation_sessions
                   SET deleted_at=?, is_playing=0, updated_at=?
                 WHERE deleted_at IS NULL
                   AND status != 'in_progress'
                """,
                (now, now),
            )
        return int(cursor.rowcount)

    def purge_soft_deleted(self, session_uuid: str) -> Dict[str, int]:
        """Permanently remove one previously soft-deleted session and its events."""
        with self.database.transaction(immediate=True) as connection:
            row = connection.execute(
                """
                SELECT id, status, deleted_at
                  FROM meditation_sessions
                 WHERE session_uuid=?
                """,
                (session_uuid,),
            ).fetchone()
            if row is None:
                raise NotFoundError("Session not found")
            if row["status"] == "in_progress":
                raise ConflictError("Stop the active session before deleting it")
            if row["deleted_at"] is None:
                raise ConflictError(
                    "Soft-delete the session before permanently deleting it"
                )
            deleted_events = int(
                connection.execute(
                    "SELECT COUNT(*) AS count FROM session_events WHERE session_id=?",
                    (row["id"],),
                ).fetchone()["count"]
            )
            connection.execute(
                "DELETE FROM session_events WHERE session_id=?", (row["id"],)
            )
            cursor = connection.execute(
                "DELETE FROM meditation_sessions WHERE id=?", (row["id"],)
            )
        return {
            "deleted_sessions": int(cursor.rowcount),
            "deleted_events": deleted_events,
        }

    def purge_all_history(self) -> Dict[str, int]:
        """Permanently remove all terminal history in one transaction.

        The operation refuses to run while any session is active so a user can
        never accidentally erase the lifecycle record backing current playback.
        """
        with self.database.transaction(immediate=True) as connection:
            active = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS count FROM meditation_sessions
                     WHERE status='in_progress'
                    """
                ).fetchone()["count"]
            )
            if active:
                raise ConflictError(
                    "Stop all active sessions before permanently deleting history"
                )
            deleted_sessions = int(
                connection.execute(
                    "SELECT COUNT(*) AS count FROM meditation_sessions"
                ).fetchone()["count"]
            )
            deleted_events = int(
                connection.execute(
                    "SELECT COUNT(*) AS count FROM session_events"
                ).fetchone()["count"]
            )
            connection.execute("DELETE FROM session_events")
            connection.execute("DELETE FROM meditation_sessions")
        return {
            "deleted_sessions": deleted_sessions,
            "deleted_events": deleted_events,
        }

    def apply_retention(self, retention_days: int) -> int:
        """Soft-delete terminal sessions before the local-calendar cutoff.

        A value of zero disables automatic retention. Active or paused sessions
        are never removed by this housekeeping path.
        """
        if retention_days <= 0:
            return 0
        now_dt = self.now_provider()
        local_today = now_dt.astimezone(self.timezone).date()
        cutoff_date = local_today - timedelta(days=retention_days)
        cutoff = utc_string(
            datetime.combine(cutoff_date, time.min, tzinfo=self.timezone)
        )
        updated_at = utc_string(now_dt)
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                """
                UPDATE meditation_sessions
                   SET deleted_at=?, updated_at=?
                 WHERE deleted_at IS NULL
                   AND status != 'in_progress'
                   AND ended_at IS NOT NULL
                   AND ended_at < ?
                """,
                (updated_at, updated_at, cutoff),
            )
        return int(cursor.rowcount)

    def reconciliation_snapshot(self) -> Dict[str, Any]:
        """Return the minimal source-of-truth state needed by Home Assistant."""
        self.recover_interrupted()
        stats = self.stats()
        with self.database.transaction() as connection:
            current_row = connection.execute(
                SESSION_SELECT
                + " WHERE s.status='in_progress' AND s.deleted_at IS NULL"
                + " ORDER BY s.id DESC LIMIT 1"
            ).fetchone()
            last_row = connection.execute(
                SESSION_SELECT
                + " WHERE s.status!='in_progress' AND s.deleted_at IS NULL"
                + " ORDER BY s.ended_at DESC, s.id DESC LIMIT 1"
            ).fetchone()
            current_phase = "idle"
            if current_row is not None:
                current_phase = "session" if current_row["is_playing"] else "paused"
                phase_event = connection.execute(
                    """
                    SELECT event_type, metadata_json FROM session_events
                     WHERE session_id=?
                       AND event_type IN (
                           'breathing_started', 'breathing_paused', 'breathing_phase'
                       )
                     ORDER BY id DESC LIMIT 1
                    """,
                    (current_row["id"],),
                ).fetchone()
                if phase_event is not None:
                    if phase_event["event_type"] == "breathing_paused":
                        current_phase = "idle"
                    else:
                        try:
                            stored_phase = json.loads(phase_event["metadata_json"]).get(
                                "phase"
                            )
                        except (json.JSONDecodeError, AttributeError):
                            stored_phase = None
                        if stored_phase in {"inhale", "hold", "exhale", "pause"}:
                            current_phase = stored_phase
        return {
            "stats": stats,
            "current_session": self._serialize(current_row)
            if current_row is not None
            else None,
            "last_session": self._serialize(last_row) if last_row is not None else None,
            "current_phase": current_phase,
        }

    def stats(self) -> Dict[str, Any]:
        self.recover_interrupted()
        now = self.now_provider().astimezone(self.timezone)
        today = now.date()
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)
        with self.database.transaction() as connection:
            rows = connection.execute(
                SESSION_SELECT
                + " WHERE s.deleted_at IS NULL ORDER BY s.started_at ASC, s.id ASC"
            ).fetchall()

        parsed: List[Tuple[sqlite3.Row, date]] = [
            (row, parse_utc(row["started_at"]).astimezone(self.timezone).date())
            for row in rows
        ]
        sessions_today = sum(1 for _, day in parsed if day == today)
        sessions_week = sum(1 for _, day in parsed if day >= week_start)
        sessions_month = sum(1 for _, day in parsed if day >= month_start)
        listened_today = sum(
            float(row["listened_duration_sec"]) for row, day in parsed if day == today
        )
        listened_week = sum(
            float(row["listened_duration_sec"])
            for row, day in parsed
            if day >= week_start
        )
        total_listened = sum(float(row["listened_duration_sec"]) for row, _ in parsed)

        active_days = {
            day for row, day in parsed if float(row["listened_duration_sec"]) > 0
        }
        cursor = today if today in active_days else today - timedelta(days=1)
        current_streak = 0
        while cursor in active_days:
            current_streak += 1
            cursor -= timedelta(days=1)
        longest_streak = 0
        running = 0
        previous: Optional[date] = None
        for day in sorted(active_days):
            running = (
                running + 1 if previous and day == previous + timedelta(days=1) else 1
            )
            longest_streak = max(longest_streak, running)
            previous = day

        minutes_by_day: List[Dict[str, Any]] = []
        for days_ago in range(6, -1, -1):
            target = today - timedelta(days=days_ago)
            seconds = sum(
                float(row["listened_duration_sec"])
                for row, day in parsed
                if day == target
            )
            minutes_by_day.append({"date": target, "minutes": round(seconds / 60.0, 2)})

        sessions_by_week: List[Dict[str, Any]] = []
        for weeks_ago in range(7, -1, -1):
            target_start = week_start - timedelta(weeks=weeks_ago)
            target_end = target_start + timedelta(days=7)
            count = sum(1 for _, day in parsed if target_start <= day < target_end)
            sessions_by_week.append({"week_start": target_start, "sessions": count})

        completion_over_time = [
            {
                "date": day,
                "completion_percent": round(float(row["completion_percent"]), 2),
            }
            for row, day in parsed[-30:]
        ]
        terminal = [row for row, _ in parsed if row["status"] != "in_progress"]
        last = terminal[-1] if terminal else None
        return {
            "sessions_today": sessions_today,
            "sessions_this_week": sessions_week,
            "sessions_this_month": sessions_month,
            "listened_sec_today": round(listened_today, 3),
            "listened_sec_this_week": round(listened_week, 3),
            "total_minutes_today": round(listened_today / 60.0, 2),
            "total_minutes_this_week": round(listened_week / 60.0, 2),
            "total_listened_sec": round(total_listened, 3),
            "current_streak_days": current_streak,
            "longest_streak_days": longest_streak,
            "last_session_duration_sec": round(float(last["listened_duration_sec"]), 3)
            if last
            else 0.0,
            "last_session_name": last["meditation_name"] if last else None,
            "minutes_by_day": minutes_by_day,
            "sessions_by_week": sessions_by_week,
            "completion_over_time": completion_over_time,
        }
