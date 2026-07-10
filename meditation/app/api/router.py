"""FastAPI v1 route definitions."""

from __future__ import annotations

import csv
import io
import platform
import re
import time as monotonic_time
import uuid
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from ..database.core import SCHEMA_VERSION
from ..models.schemas import (
    BreathingPhaseRequest,
    BreathingPhaseResponse,
    DeleteResponse,
    DiagnosticsResponse,
    ExportResponse,
    HealthResponse,
    LifecycleRequest,
    MeditationResponse,
    PurgeHistoryRequest,
    PurgeResponse,
    PurgeSessionRequest,
    SessionListResponse,
    SessionResponse,
    SessionStartRequest,
    SettingsResponse,
    SettingsUpdate,
    SoundResponse,
    StatsResponse,
)
from ..services.errors import NotFoundError


def _safe_csv_value(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _safe_file(root: Path, relative_path: str) -> Optional[Path]:
    root = root.resolve()
    candidate = (root / relative_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


def build_api_router() -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    @router.get("/health", response_model=HealthResponse)
    def health(request: Request) -> Dict[str, Any]:
        database = request.app.state.database
        if not database.integrity_check():
            raise RuntimeError("Database integrity check failed")
        return {
            "status": "ok",
            "version": request.app.state.config.app_version,
            "schema_version": database.schema_version(),
            "database": "ok",
        }

    @router.get("/meditations", response_model=List[MeditationResponse])
    def meditations(request: Request) -> List[Dict[str, Any]]:
        return request.app.state.catalog.meditations()

    @router.get("/sounds", response_model=List[SoundResponse])
    def sounds(request: Request) -> List[Dict[str, Any]]:
        return request.app.state.catalog.sounds()

    @router.get("/settings", response_model=SettingsResponse)
    def get_settings(request: Request) -> Dict[str, Any]:
        return request.app.state.settings.get()

    @router.put("/settings", response_model=SettingsResponse)
    async def update_settings(request: Request, body: SettingsUpdate) -> Dict[str, Any]:
        settings = request.app.state.settings.update(body)
        if "retention_days" in body.model_fields_set:
            request.app.state.sessions.apply_retention(settings["retention_days"])
        await request.app.state.reconcile_home_assistant(force=True)
        return settings

    @router.post("/settings/reset", response_model=SettingsResponse)
    async def reset_settings(request: Request) -> Dict[str, Any]:
        settings = request.app.state.settings.reset_all()
        await request.app.state.reconcile_home_assistant(force=True)
        return settings

    @router.post("/settings/breathing/reset", response_model=SettingsResponse)
    def reset_breathing_settings(request: Request) -> Dict[str, Any]:
        return request.app.state.settings.reset_breathing()

    @router.post("/sessions", response_model=SessionResponse, status_code=201)
    async def start_session(
        request: Request, body: SessionStartRequest
    ) -> Dict[str, Any]:
        session, created = request.app.state.sessions.start_with_result(body)
        if created:
            settings = request.app.state.settings.get()
            stats = request.app.state.sessions.stats()
            await request.app.state.publisher.publish_session(
                "started",
                session,
                stats,
                settings["home_assistant_entities_enabled"],
                settings["fire_home_assistant_events"],
            )
        return session

    @router.get("/sessions", response_model=SessionListResponse)
    def sessions(
        request: Request,
        page: int = Query(1, ge=1),
        page_size: int = Query(25, ge=1, le=100),
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        meditation_id: Optional[int] = Query(None, ge=1),
        status: Optional[
            Literal["in_progress", "completed", "stopped_early", "interrupted"]
        ] = None,
    ) -> Dict[str, Any]:
        if date_from and date_to and date_from > date_to:
            raise ValueError("date_from must not be after date_to")
        return request.app.state.sessions.list(
            page, page_size, date_from, date_to, meditation_id, status
        )

    @router.post("/sessions/purge", response_model=PurgeResponse)
    async def purge_history(
        request: Request, body: PurgeHistoryRequest
    ) -> Dict[str, int]:
        result = request.app.state.sessions.purge_all_history()
        await request.app.state.reconcile_home_assistant(force=True)
        return result

    @router.post("/sessions/{session_uuid}/purge", response_model=PurgeResponse)
    async def purge_session(
        request: Request, session_uuid: str, body: PurgeSessionRequest
    ) -> Dict[str, int]:
        result = request.app.state.sessions.purge_soft_deleted(session_uuid)
        await request.app.state.reconcile_home_assistant(force=True)
        return result

    @router.get("/sessions/{session_uuid}", response_model=SessionResponse)
    def session_detail(request: Request, session_uuid: str) -> Dict[str, Any]:
        return request.app.state.sessions.get(session_uuid)

    async def _lifecycle(
        request: Request,
        session_uuid: str,
        action: str,
        body: LifecycleRequest,
    ) -> Dict[str, Any]:
        session, applied = request.app.state.sessions.lifecycle_with_result(
            session_uuid, action, body
        )
        settings = request.app.state.settings.get()
        if applied and action != "heartbeat":
            stats = request.app.state.sessions.stats()
            event_action = {
                "pause": "paused",
                "resume": "resumed",
                "stop": "stopped",
                "complete": "completed",
            }[action]
            await request.app.state.publisher.publish_session(
                event_action,
                session,
                stats,
                settings["home_assistant_entities_enabled"],
                settings["fire_home_assistant_events"],
            )
        elif applied and (
            settings["home_assistant_entities_enabled"]
            and request.app.state.publisher.full_update_due(
                settings["entity_update_interval_sec"]
            )
        ):
            await request.app.state.publisher.publish_session(
                "heartbeat",
                session,
                request.app.state.sessions.stats(),
                True,
                False,
            )
        return session

    @router.post("/sessions/{session_uuid}/heartbeat", response_model=SessionResponse)
    async def heartbeat(
        request: Request, session_uuid: str, body: LifecycleRequest
    ) -> Dict[str, Any]:
        return await _lifecycle(request, session_uuid, "heartbeat", body)

    @router.post("/sessions/{session_uuid}/pause", response_model=SessionResponse)
    async def pause(
        request: Request, session_uuid: str, body: LifecycleRequest
    ) -> Dict[str, Any]:
        return await _lifecycle(request, session_uuid, "pause", body)

    @router.post("/sessions/{session_uuid}/resume", response_model=SessionResponse)
    async def resume(
        request: Request, session_uuid: str, body: LifecycleRequest
    ) -> Dict[str, Any]:
        return await _lifecycle(request, session_uuid, "resume", body)

    @router.post("/sessions/{session_uuid}/stop", response_model=SessionResponse)
    async def stop(
        request: Request, session_uuid: str, body: LifecycleRequest
    ) -> Dict[str, Any]:
        return await _lifecycle(request, session_uuid, "stop", body)

    @router.post("/sessions/{session_uuid}/complete", response_model=SessionResponse)
    async def complete(
        request: Request, session_uuid: str, body: LifecycleRequest
    ) -> Dict[str, Any]:
        return await _lifecycle(request, session_uuid, "complete", body)

    @router.post("/breathing/phase", response_model=BreathingPhaseResponse)
    async def breathing_phase(
        request: Request, body: BreathingPhaseRequest
    ) -> Dict[str, bool]:
        if body.session_uuid:
            request.app.state.sessions.breathing_event(
                body.session_uuid,
                body.event_id or str(uuid.uuid4()),
                body.phase != "idle",
                body.phase,
            )
        key = body.session_uuid or "global"
        now = monotonic_time.monotonic()
        request.app.state.publisher.remember_breathing_phase(body.phase)
        last = request.app.state.phase_publish_times.get(key, 0.0)
        if now - last < 0.5:
            return {"accepted": True, "published": False}
        request.app.state.phase_publish_times[key] = now
        settings = request.app.state.settings.get()
        published = await request.app.state.publisher.publish_breathing_phase(
            body.phase,
            body.session_uuid,
            settings["home_assistant_entities_enabled"],
            settings["fire_home_assistant_events"],
        )
        return {"accepted": True, "published": published}

    @router.delete("/sessions/{session_uuid}", response_model=DeleteResponse)
    async def delete_session(request: Request, session_uuid: str) -> Dict[str, int]:
        result = {"deleted": request.app.state.sessions.delete(session_uuid)}
        await request.app.state.reconcile_home_assistant(force=True)
        return result

    @router.delete("/sessions", response_model=DeleteResponse)
    async def clear_history(request: Request) -> Dict[str, int]:
        result = {"deleted": request.app.state.sessions.delete_all()}
        await request.app.state.reconcile_home_assistant(force=True)
        return result

    @router.get("/stats", response_model=StatsResponse)
    def stats(request: Request) -> Dict[str, Any]:
        return request.app.state.sessions.stats()

    @router.get("/export.json", response_model=ExportResponse)
    def export_json(request: Request) -> Response:
        payload = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": request.app.state.now_string(),
            "sessions": request.app.state.sessions.all_sessions(),
        }
        return JSONResponse(
            payload,
            headers={
                "Content-Disposition": 'attachment; filename="meditation-history.json"'
            },
        )

    @router.get("/export.csv")
    def export_csv(request: Request) -> Response:
        sessions = request.app.state.sessions.all_sessions()
        fields = [
            "session_uuid",
            "meditation_name",
            "sound_name",
            "started_at",
            "ended_at",
            "planned_duration_sec",
            "listened_duration_sec",
            "paused_duration_sec",
            "completion_percent",
            "status",
        ]
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for session in sessions:
            writer.writerow({key: _safe_csv_value(session.get(key)) for key in fields})
        return Response(
            stream.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="meditation-history.csv"'
            },
        )

    @router.get("/diagnostics", response_model=DiagnosticsResponse)
    def diagnostics(request: Request) -> Dict[str, Any]:
        database = request.app.state.database
        size = 0
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(database.path) + suffix)
            if candidate.is_file():
                size += candidate.stat().st_size
        publisher = request.app.state.publisher
        return {
            "add_on_version": request.app.state.config.app_version,
            "schema_version": database.schema_version(),
            "home_assistant_connection": publisher.connection_state,
            "counts": database.table_counts(),
            "database_size_bytes": size,
            "last_successful_entity_update": publisher.last_successful_update,
            "recent_sanitized_errors": publisher.recent_errors,
            "architecture": platform.machine() or "unknown",
            "python_version": platform.python_version(),
            "frontend_version": request.app.state.config.frontend_version,
        }

    @router.get("/audio/{kind}/{slug}", include_in_schema=False)
    def audio(request: Request, kind: str, slug: str) -> Response:
        if not re.fullmatch(r"[a-z0-9-]{1,80}", slug):
            raise NotFoundError("Audio asset not found")
        try:
            relative = request.app.state.catalog.resolve_audio(kind, slug)
        except KeyError:
            raise NotFoundError("Audio asset not found")
        candidate = _safe_file(request.app.state.config.audio_dir, relative)
        if candidate is None:
            raise NotFoundError("Audio asset not found")
        return FileResponse(candidate, media_type="audio/wav")

    return router
