"""Environment-backed application configuration.

Only non-secret settings are represented in diagnostics.  The Supervisor token
is intentionally read by the Home Assistant publisher and is never exposed by
this object or logged.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class AppConfig:
    database_path: Path
    static_dir: Path
    audio_dir: Path
    allow_direct: bool
    heartbeat_timeout_sec: int
    heartbeat_cap_sec: int
    recovery_interval_sec: float
    supervisor_url: str
    app_version: str
    frontend_version: str
    timezone_name: str

    @classmethod
    def from_env(cls) -> "AppConfig":
        app_dir = Path(__file__).resolve().parent
        data_dir = Path(os.getenv("MEDITATION_DATA_DIR", "/data"))
        configured_static = os.getenv("MEDITATION_STATIC_DIR")
        if configured_static:
            static_dir = Path(configured_static)
        elif Path("/app/static").exists():
            static_dir = Path("/app/static")
        elif (app_dir.parent / "static").exists():
            static_dir = app_dir.parent / "static"
        else:
            static_dir = app_dir / "static"
        database_path = Path(
            os.getenv("MEDITATION_DB_PATH", str(data_dir / "meditation.db"))
        )
        return cls(
            database_path=database_path,
            static_dir=static_dir,
            audio_dir=Path(
                os.getenv("MEDITATION_AUDIO_DIR", str(static_dir / "audio"))
            ),
            allow_direct=_env_bool("MEDITATION_ALLOW_DIRECT", False),
            heartbeat_timeout_sec=max(
                20, int(os.getenv("MEDITATION_HEARTBEAT_TIMEOUT_SEC", "45"))
            ),
            heartbeat_cap_sec=max(
                5, int(os.getenv("MEDITATION_HEARTBEAT_CAP_SEC", "30"))
            ),
            recovery_interval_sec=max(
                1.0, float(os.getenv("MEDITATION_RECOVERY_INTERVAL_SEC", "15"))
            ),
            supervisor_url=os.getenv(
                "SUPERVISOR_API_URL", "http://supervisor/core/api"
            ).rstrip("/"),
            app_version=os.getenv("MEDITATION_VERSION") or "1.1.0",
            frontend_version=os.getenv("MEDITATION_FRONTEND_VERSION") or "1.1.0",
            timezone_name=os.getenv("TZ", "UTC"),
        )
