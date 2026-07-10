"""Typed settings persistence with relational reference checks."""

from __future__ import annotations

from typing import Any, Dict

from ..database import Database
from ..models.schemas import SettingsUpdate
from .errors import NotFoundError
from .time_utils import utc_now, utc_string


BOOLEAN_COLUMNS = {
    "end_chime_enabled",
    "remember_last_meditation",
    "remember_last_sound",
    "auto_resume_interrupted",
    "breathing_animation_enabled",
    "start_breathing_with_session",
    "breathing_cue_sound_enabled",
    "home_assistant_entities_enabled",
    "fire_home_assistant_events",
}


class SettingsService:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def _serialize(row: Any) -> Dict[str, Any]:
        result = dict(row)
        result.pop("id", None)
        for key in BOOLEAN_COLUMNS:
            result[key] = bool(result[key])
        result["default_meditation_id"] = int(result["default_meditation_id"])
        if result["default_sound_id"] is not None:
            result["default_sound_id"] = int(result["default_sound_id"])
        result["database_location"] = "/data/meditation.db"
        return result

    def get(self) -> Dict[str, Any]:
        rows = self.database.rows("SELECT * FROM user_settings WHERE id=1")
        return self._serialize(rows[0])

    def update(self, patch: SettingsUpdate) -> Dict[str, Any]:
        values = patch.model_dump(exclude_unset=True)
        now = utc_string(utc_now())
        with self.database.transaction(immediate=True) as connection:
            if "default_meditation_id" in values:
                exists = connection.execute(
                    "SELECT 1 FROM meditations WHERE id=? AND enabled=1",
                    (values["default_meditation_id"],),
                ).fetchone()
                if not exists:
                    raise NotFoundError("The selected meditation does not exist")
            if "default_sound_id" in values and values["default_sound_id"] is not None:
                exists = connection.execute(
                    "SELECT 1 FROM sounds WHERE id=? AND enabled=1",
                    (values["default_sound_id"],),
                ).fetchone()
                if not exists:
                    raise NotFoundError("The selected sound does not exist")
            for key in BOOLEAN_COLUMNS.intersection(values):
                values[key] = int(values[key])
            merged = dict(
                connection.execute("SELECT * FROM user_settings WHERE id=1").fetchone()
            )
            merged.update(values)
            connection.execute(
                """
                UPDATE user_settings SET
                    default_meditation_id=?, default_duration_sec=?,
                    end_chime_enabled=?, chime_volume=?,
                    remember_last_meditation=?, remember_last_sound=?,
                    auto_resume_interrupted=?, breathing_animation_enabled=?,
                    inhale_sec=?, hold_sec=?, exhale_sec=?, pause_sec=?,
                    start_breathing_with_session=?, breathing_cue_sound_enabled=?,
                    reduced_motion_override=?, default_sound_id=?, sound_volume=?,
                    voice_volume=?, fade_in_sec=?, fade_out_sec=?, retention_days=?,
                    home_assistant_entities_enabled=?, entity_update_interval_sec=?,
                    fire_home_assistant_events=?, updated_at=?
                WHERE id=1
                """,
                (
                    merged["default_meditation_id"],
                    merged["default_duration_sec"],
                    merged["end_chime_enabled"],
                    merged["chime_volume"],
                    merged["remember_last_meditation"],
                    merged["remember_last_sound"],
                    merged["auto_resume_interrupted"],
                    merged["breathing_animation_enabled"],
                    merged["inhale_sec"],
                    merged["hold_sec"],
                    merged["exhale_sec"],
                    merged["pause_sec"],
                    merged["start_breathing_with_session"],
                    merged["breathing_cue_sound_enabled"],
                    merged["reduced_motion_override"],
                    merged["default_sound_id"],
                    merged["sound_volume"],
                    merged["voice_volume"],
                    merged["fade_in_sec"],
                    merged["fade_out_sec"],
                    merged["retention_days"],
                    merged["home_assistant_entities_enabled"],
                    merged["entity_update_interval_sec"],
                    merged["fire_home_assistant_events"],
                    now,
                ),
            )
            row = connection.execute(
                "SELECT * FROM user_settings WHERE id=1"
            ).fetchone()
        return self._serialize(row)

    def reset_breathing(self) -> Dict[str, Any]:
        return self.update(
            SettingsUpdate(
                breathing_animation_enabled=True,
                inhale_sec=4,
                hold_sec=0,
                exhale_sec=6,
                pause_sec=0,
                start_breathing_with_session=True,
                breathing_cue_sound_enabled=False,
                reduced_motion_override="system",
            )
        )

    def reset_all(self) -> Dict[str, Any]:
        with self.database.transaction() as connection:
            meditation_id = int(
                connection.execute(
                    "SELECT id FROM meditations WHERE slug='calm-relax'"
                ).fetchone()["id"]
            )
            sound_id = int(
                connection.execute(
                    "SELECT id FROM sounds WHERE slug='gentle-rain'"
                ).fetchone()["id"]
            )
        return self.update(
            SettingsUpdate(
                default_meditation_id=meditation_id,
                default_duration_sec=600,
                end_chime_enabled=True,
                chime_volume=0.70,
                remember_last_meditation=True,
                remember_last_sound=True,
                auto_resume_interrupted=False,
                breathing_animation_enabled=True,
                inhale_sec=4,
                hold_sec=0,
                exhale_sec=6,
                pause_sec=0,
                start_breathing_with_session=True,
                breathing_cue_sound_enabled=False,
                reduced_motion_override="system",
                default_sound_id=sound_id,
                sound_volume=0.70,
                voice_volume=0.90,
                fade_in_sec=2,
                fade_out_sec=2,
                retention_days=0,
                home_assistant_entities_enabled=True,
                entity_update_interval_sec=30,
                fire_home_assistant_events=True,
            )
        )
