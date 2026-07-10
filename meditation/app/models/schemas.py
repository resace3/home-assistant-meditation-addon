"""Strict Pydantic request and response models for API v1."""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


IDEMPOTENCY_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$"
SESSION_UUID_PATTERN = (
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-"
    r"[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$"
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class MeditationResponse(StrictModel):
    id: int
    slug: str
    name: str
    description: str
    category: str
    default_duration_sec: int
    audio_url: str
    enabled: bool


class SoundResponse(StrictModel):
    id: int
    slug: str
    name: str
    category: str
    default_volume: float
    loop_enabled: bool
    license_name: str
    attribution: str
    audio_url: str
    enabled: bool


class SettingsResponse(StrictModel):
    default_meditation_id: int
    default_duration_sec: int
    end_chime_enabled: bool
    chime_volume: float
    remember_last_meditation: bool
    remember_last_sound: bool
    auto_resume_interrupted: bool
    breathing_animation_enabled: bool
    inhale_sec: int
    hold_sec: int
    exhale_sec: int
    pause_sec: int
    start_breathing_with_session: bool
    breathing_cue_sound_enabled: bool
    reduced_motion_override: Literal["system", "reduce", "allow"]
    default_sound_id: Optional[int]
    sound_volume: float
    voice_volume: float
    fade_in_sec: int
    fade_out_sec: int
    retention_days: int
    home_assistant_entities_enabled: bool
    entity_update_interval_sec: int
    fire_home_assistant_events: bool
    database_location: Literal["/data/meditation.db"] = "/data/meditation.db"
    updated_at: str


class SettingsUpdate(StrictModel):
    default_meditation_id: Optional[int] = Field(None, ge=1)
    default_duration_sec: Optional[int] = Field(None, ge=60, le=7200)
    end_chime_enabled: Optional[bool] = None
    chime_volume: Optional[float] = Field(None, ge=0, le=1)
    remember_last_meditation: Optional[bool] = None
    remember_last_sound: Optional[bool] = None
    auto_resume_interrupted: Optional[bool] = None
    breathing_animation_enabled: Optional[bool] = None
    inhale_sec: Optional[int] = Field(None, ge=1, le=20)
    hold_sec: Optional[int] = Field(None, ge=0, le=20)
    exhale_sec: Optional[int] = Field(None, ge=1, le=20)
    pause_sec: Optional[int] = Field(None, ge=0, le=20)
    start_breathing_with_session: Optional[bool] = None
    breathing_cue_sound_enabled: Optional[bool] = None
    reduced_motion_override: Optional[Literal["system", "reduce", "allow"]] = None
    default_sound_id: Optional[int] = Field(None, ge=1)
    sound_volume: Optional[float] = Field(None, ge=0, le=1)
    voice_volume: Optional[float] = Field(None, ge=0, le=1)
    fade_in_sec: Optional[int] = Field(None, ge=0, le=30)
    fade_out_sec: Optional[int] = Field(None, ge=0, le=30)
    retention_days: Optional[int] = Field(None, ge=0, le=3650)
    home_assistant_entities_enabled: Optional[bool] = None
    entity_update_interval_sec: Optional[int] = Field(None, ge=10, le=3600)
    fire_home_assistant_events: Optional[bool] = None

    @model_validator(mode="after")
    def require_at_least_one_setting(self) -> "SettingsUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one setting must be provided")
        return self


class SessionStartRequest(StrictModel):
    meditation_id: int = Field(ge=1)
    sound_id: Optional[int] = Field(None, ge=1)
    planned_duration_sec: int = Field(ge=1, le=14400)
    idempotency_key: str = Field(
        min_length=8, max_length=128, pattern=IDEMPOTENCY_PATTERN
    )
    session_uuid: Optional[str] = Field(
        None, min_length=36, max_length=36, pattern=SESSION_UUID_PATTERN
    )


class LifecycleRequest(StrictModel):
    event_id: str = Field(min_length=8, max_length=128, pattern=IDEMPOTENCY_PATTERN)
    listened_position_sec: Optional[float] = Field(None, ge=0, le=14400)


class BreathingEventRequest(StrictModel):
    event_id: str = Field(min_length=8, max_length=128, pattern=IDEMPOTENCY_PATTERN)
    active: bool
    phase: Optional[Literal["inhale", "hold", "exhale", "pause"]] = None


class BreathingPhaseRequest(StrictModel):
    event_id: Optional[str] = Field(
        None, min_length=8, max_length=128, pattern=IDEMPOTENCY_PATTERN
    )
    phase: Literal["inhale", "hold", "exhale", "pause", "idle"]
    session_uuid: Optional[str] = Field(
        None, min_length=36, max_length=36, pattern=SESSION_UUID_PATTERN
    )


SessionStatus = Literal["in_progress", "completed", "stopped_early", "interrupted"]


class SessionResponse(StrictModel):
    session_uuid: str
    meditation_id: int
    meditation_name: str
    sound_id: Optional[int]
    sound_name: Optional[str]
    started_at: str
    ended_at: Optional[str]
    planned_duration_sec: int
    listened_duration_sec: float
    paused_duration_sec: float
    completion_percent: float
    completed: bool
    status: SessionStatus
    is_playing: bool
    last_heartbeat_at: str
    created_at: str
    updated_at: str
    deleted_at: Optional[str]


class SessionListResponse(StrictModel):
    items: List[SessionResponse]
    total: int
    page: int
    page_size: int
    pages: int


class DeleteResponse(StrictModel):
    deleted: int


class PurgeSessionRequest(StrictModel):
    confirmation: Literal["DELETE_SESSION_PERMANENTLY"]


class PurgeHistoryRequest(StrictModel):
    confirmation: Literal["DELETE_ALL_MEDITATION_HISTORY"]


class PurgeResponse(StrictModel):
    deleted_sessions: int
    deleted_events: int


class BreathingPhaseResponse(StrictModel):
    accepted: bool
    published: bool


class DailyMinutes(StrictModel):
    date: date
    minutes: float


class WeeklySessions(StrictModel):
    week_start: date
    sessions: int


class CompletionPoint(StrictModel):
    date: date
    completion_percent: float


class StatsResponse(StrictModel):
    sessions_today: int
    sessions_this_week: int
    sessions_this_month: int
    listened_sec_today: float
    listened_sec_this_week: float
    total_minutes_today: float
    total_minutes_this_week: float
    total_listened_sec: float
    current_streak_days: int
    longest_streak_days: int
    last_session_duration_sec: float
    last_session_name: Optional[str]
    minutes_by_day: List[DailyMinutes]
    sessions_by_week: List[WeeklySessions]
    completion_over_time: List[CompletionPoint]


class HealthResponse(StrictModel):
    status: Literal["ok"]
    version: str
    schema_version: int
    database: Literal["ok"]


class DiagnosticsResponse(StrictModel):
    add_on_version: str
    schema_version: int
    home_assistant_connection: Literal["connected", "unavailable", "disabled"]
    counts: Dict[str, int]
    database_size_bytes: int
    last_successful_entity_update: Optional[str]
    recent_sanitized_errors: List[str]
    architecture: str
    python_version: str
    frontend_version: str


class ExportResponse(StrictModel):
    schema_version: int
    exported_at: str
    sessions: List[SessionResponse]
