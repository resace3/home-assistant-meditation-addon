"""FastAPI application entrypoint for the Meditation Home Assistant add-on."""

from __future__ import annotations

import asyncio
import re
import time
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response

from .api import build_api_router
from .config import AppConfig
from .database import Database
from .logging_config import configure_logging
from .services import CatalogService, SessionService, SettingsService
from .services.errors import DomainError
from .services.home_assistant import HomeAssistantPublisher
from .services.time_utils import utc_now, utc_string


LOGGER = configure_logging()
MUTATION_HEADER = "X-Meditation-Request"
INGRESS_PROXY = "172.30.32.2"
UUID_IN_PATH = re.compile(
    r"(?i)(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-"
    r"[89ab][0-9a-f]{3}-[0-9a-f]{12}(?![0-9a-f])"
)


def _safe_static(root: Path, relative: str) -> Optional[Path]:
    root = root.resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _ingress_allowed(request: Request, config: AppConfig) -> bool:
    if config.allow_direct:
        return True
    client = request.client.host if request.client else ""
    if client in {INGRESS_PROXY, "::ffff:" + INGRESS_PROXY}:
        return True
    if request.url.path == "/api/v1/health" and client in {
        "127.0.0.1",
        "::1",
        "localhost",
    }:
        return True
    return False


def _safe_route_name(request: Request) -> str:
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    if isinstance(template, str):
        return template
    return UUID_IN_PATH.sub("{session_uuid}", request.url.path)


def create_app(
    config: Optional[AppConfig] = None,
    publisher: Optional[HomeAssistantPublisher] = None,
) -> FastAPI:
    config = config or AppConfig.from_env()
    database = Database(config.database_path)
    sessions = SessionService(
        database,
        heartbeat_timeout_sec=config.heartbeat_timeout_sec,
        heartbeat_cap_sec=config.heartbeat_cap_sec,
        timezone_name=config.timezone_name,
    )
    reconciliation_lock = asyncio.Lock()

    async def reconcile_home_assistant(
        application: FastAPI, force: bool = False
    ) -> bool:
        async with reconciliation_lock:
            settings = application.state.settings.get()
            if (
                not settings["home_assistant_entities_enabled"]
                or not application.state.publisher.enabled
            ):
                return False
            if not force and not application.state.publisher.full_update_due(
                settings["entity_update_interval_sec"]
            ):
                return False
            snapshot = await asyncio.to_thread(sessions.reconciliation_snapshot)
            return await application.state.publisher.publish_reconciliation(
                snapshot["stats"],
                snapshot["current_session"],
                snapshot["last_session"],
                snapshot["current_phase"],
                True,
            )

    async def run_maintenance(application: FastAPI, force: bool = False) -> int:
        recovered = await asyncio.to_thread(sessions.recover_interrupted_details)
        if recovered:
            LOGGER.info(
                "Recovered interrupted sessions", extra={"status": len(recovered)}
            )
        await reconcile_home_assistant(application, force=force or bool(recovered))
        return len(recovered)

    async def recovery_worker(
        application: FastAPI, shutdown_event: asyncio.Event
    ) -> None:
        while not shutdown_event.is_set():
            try:
                await asyncio.wait_for(
                    shutdown_event.wait(), timeout=config.recovery_interval_sec
                )
            except asyncio.TimeoutError:
                application.state.recovery_cycles += 1
                try:
                    await run_maintenance(application)
                except Exception as error:  # keep the durability worker alive
                    LOGGER.error(
                        "Background recovery failed",
                        extra={"error_type": type(error).__name__},
                    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        database.initialize(utc_string(utc_now()))
        retained = sessions.apply_retention(
            application.state.settings.get()["retention_days"]
        )
        if retained:
            LOGGER.info("Applied session retention", extra={"status": retained})
        await run_maintenance(application, force=True)
        shutdown_event = asyncio.Event()
        worker = asyncio.create_task(
            recovery_worker(application, shutdown_event),
            name="meditation-stale-session-recovery",
        )
        application.state.recovery_task = worker
        application.state.recovery_worker_stopped = False
        try:
            yield
        finally:
            shutdown_event.set()
            await worker
            application.state.recovery_task = None
            application.state.recovery_worker_stopped = True

    application = FastAPI(
        title="Meditation Add-on API",
        version=config.app_version,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        lifespan=lifespan,
    )
    application.state.config = config
    application.state.database = database
    application.state.catalog = CatalogService(database)
    application.state.settings = SettingsService(database)
    application.state.sessions = sessions
    application.state.publisher = publisher or HomeAssistantPublisher(
        config.supervisor_url
    )
    application.state.phase_publish_times = {}
    application.state.now_string = lambda: utc_string(utc_now())
    application.state.recovery_task = None
    application.state.recovery_cycles = 0
    application.state.recovery_worker_stopped = True
    application.state.reconcile_home_assistant = partial(
        reconcile_home_assistant, application
    )

    @application.middleware("http")
    async def security_and_logging(request: Request, call_next: Any) -> Response:
        started = time.perf_counter()
        if not _ingress_allowed(request, config):
            response: Response = JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "ingress_required",
                        "message": "Access is only available through Home Assistant Ingress",
                    }
                },
            )
        elif (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and request.url.path.startswith("/api/")
            and request.headers.get(MUTATION_HEADER) != "1"
        ):
            response = JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "mutation_header_required",
                        "message": "The required same-origin mutation header is missing",
                    }
                },
            )
        else:
            if (
                request.method != "OPTIONS"
                and request.url.path.startswith("/api/v1/")
                and request.url.path != "/api/v1/health"
            ):
                await run_maintenance(application)
            response = await call_next(request)

        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'self'; object-src 'none'; "
            "frame-ancestors 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; "
            "media-src 'self' blob:; connect-src 'self'"
        )
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=()"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        LOGGER.info(
            "HTTP request",
            extra={
                "method": request.method,
                "route": _safe_route_name(request),
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return response

    @application.exception_handler(DomainError)
    async def domain_error_handler(
        request: Request, error: DomainError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code,
            content={"error": {"code": error.code, "message": error.message}},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        details = [
            {
                "location": [str(part) for part in item.get("loc", ())],
                "message": item.get("msg", "Invalid value"),
                "type": item.get("type", "validation_error"),
            }
            for item in error.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed",
                    "details": details,
                }
            },
        )

    @application.exception_handler(ValueError)
    async def value_error_handler(request: Request, error: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "invalid_request", "message": str(error)}},
        )

    @application.exception_handler(Exception)
    async def unexpected_error_handler(
        request: Request, error: Exception
    ) -> JSONResponse:
        LOGGER.error(
            "Unhandled request error",
            extra={
                "error_type": type(error).__name__,
                "route": _safe_route_name(request),
            },
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "An internal error occurred",
                }
            },
        )

    application.include_router(build_api_router())

    @application.api_route(
        "/api/{unmatched_path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        include_in_schema=False,
    )
    async def unmatched_api(unmatched_path: str) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"error": {"code": "not_found", "message": "API route not found"}},
        )

    @application.get("/static/{asset_path:path}", include_in_schema=False)
    async def static_asset(asset_path: str) -> Response:
        candidate = _safe_static(config.static_dir, asset_path)
        if candidate is None:
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "not_found", "message": "Asset not found"}},
            )
        return FileResponse(candidate)

    @application.get("/{frontend_path:path}", include_in_schema=False)
    async def frontend(frontend_path: str) -> Response:
        if frontend_path:
            candidate = _safe_static(config.static_dir, frontend_path)
            if candidate is not None:
                return FileResponse(candidate)
        index = _safe_static(config.static_dir, "index.html")
        if index is not None:
            return FileResponse(index, media_type="text/html")
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "frontend_unavailable",
                    "message": "The frontend bundle is not installed",
                }
            },
        )

    return application


app = create_app()
