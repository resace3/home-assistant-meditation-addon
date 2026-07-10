# Architecture

## Goals and boundaries

Meditation is a self-contained Home Assistant App (the current name for an
add-on). It is designed for a single Home Assistant installation, uses no
public cloud at runtime, and treats Home Assistant Ingress as the only
production browser entry point. It does not modify Home Assistant `.storage`,
configuration YAML, or Recorder database files.

The implementation favors a small auditable stack:

- React + TypeScript + Vite for the responsive browser UI
- browser-native audio elements for two independently mixed audio layers
- FastAPI + Pydantic for versioned JSON and export APIs
- Uvicorn on internal TCP port `8099`
- SQLite WAL mode at `/data/meditation.db`
- Home Assistant Core REST proxy for state and event publishing

## Runtime topology

```mermaid
flowchart TB
  subgraph Browser["Authenticated Home Assistant browser"]
    UI["React UI"]
    Voice["Guidance audio element"]
    Ambient["Looping ambience element"]
    Breath["Breathing state machine"]
  end
  subgraph App["Meditation container"]
    API["FastAPI /api/v1"]
    Static["Compiled UI + original WAV files"]
    DB["SQLite /data/meditation.db"]
    Publisher["Home Assistant publisher"]
  end
  Supervisor["Supervisor Ingress\n172.30.32.2"]
  Core["Home Assistant Core REST API"]
  Recorder["Recorder database"]

  Browser --> Supervisor --> API
  API --> Static
  UI --> Voice
  UI --> Ambient
  UI --> Breath
  API <--> DB
  API --> Publisher -->|"server-side token"| Core --> Recorder
```

The container declares Ingress but no `ports`, `host_network`, or host mount.
Home Assistant routes an authenticated Ingress request to port `8099`. The
backend's production policy accepts Supervisor Ingress traffic and rejects
direct sources; local development requires the explicit
`MEDITATION_ALLOW_DIRECT=true` escape hatch. That flag is fixed to `false` in
the installed App metadata.

Ingress headers are trusted only from the Supervisor source. The browser never
sees `SUPERVISOR_TOKEN`. Uvicorn disables proxy-header address rewriting so the
backend can validate the raw TCP peer as `172.30.32.2`; an external
`X-Forwarded-For` value must not replace that trusted source address.

## Arbitrary Ingress paths

Ingress prefixes are generated per installation and can change. The frontend
therefore:

- builds with relative asset paths;
- derives API and audio requests from the current base path;
- never assumes the application is mounted at `/`;
- does not use an external CDN or origin.

The backend serves the single-page application fallback only for safe GET/HEAD
routes and keeps `/api/v1` distinct from static media.

## Session lifecycle and listened time

```mermaid
stateDiagram-v2
  [*] --> Playing: start + idempotency key
  Playing --> Playing: bounded heartbeat
  Playing --> Paused: pause
  Paused --> Playing: resume
  Playing --> Completed: complete
  Playing --> StoppedEarly: stop
  Paused --> StoppedEarly: stop
  Playing --> Interrupted: heartbeat timeout
  Paused --> Interrupted: abandoned recovery policy
  Completed --> [*]
  StoppedEarly --> [*]
  Interrupted --> [*]
```

The server, not the audio element's displayed clock, is authoritative. A start
request supplies a unique idempotency key. Heartbeats arrive only while playing
and include their own idempotency keys. Each accounting interval is capped, so
a closed tab or lost connection cannot count indefinitely. Pause closes the
current active interval; resume begins a new one. Terminal actions are
idempotent and record only accounted active time.

UTC timestamps are stored. Calendar summaries use the requested/Home Assistant
timezone boundary and the browser formats returned timestamps for display.

## Persistence

SQLite is kept under Home Assistant-managed `/data`, outside the immutable
application image. Startup applies each numbered migration once and then
upserts built-in catalog metadata without recreating user tables. WAL and a
busy timeout support simultaneous heartbeat and read requests.

App backups are configured as `cold`, so Home Assistant stops Meditation before
capturing `/data`. See [database](database.md) and
[backup and updates](backup-and-update.md).

## Home Assistant publishing

The `homeassistant_api: true` permission supplies server-side access to
`http://supervisor/core/api`. No Supervisor API permission is requested. The
publisher writes stable states and fires selected lifecycle events when enabled.
Publishing failure does not corrupt or roll back local session history; the
connection state and last sanitized error are exposed in diagnostics.

REST-published states are state-machine entries and may not appear as entities
in the entity registry. Recorder can retain their state changes unless excluded.
The App never writes Recorder tables directly.

## Container build

The Dockerfile has two stages:

1. A digest-pinned multi-architecture Node image runs `npm ci` and builds the
   locked frontend dependency graph.
2. A digest-pinned multi-architecture Home Assistant base image installs pinned
   Python dependencies into `/opt/venv`, copies the backend and audio, then
   overlays the compiled frontend.

Since Supervisor 2026.04, `build.yaml` and automatic `BUILD_FROM` injection are
deprecated. This repository intentionally has no `build.yaml`; the Dockerfile
uses an explicit `FROM` and defines `BUILD_VERSION` / `BUILD_ARCH` plus required
`io.hass.*` labels. CI builds `linux/amd64` and `linux/arm64` without pushing.

At runtime `/run.sh` prepares only `/data`, then uses `su-exec` to run Uvicorn
as the unprivileged `meditation` user. The image includes no compiler toolchain,
Node runtime, or source-map files.

## Failure isolation

- Home Assistant publishing is best-effort; SQLite remains the system of record.
- A browser disconnect becomes a bounded interruption, not a completed session.
- Audio autoplay failure leaves the session stopped until a user gesture.
- Invalid settings are rejected before database update.
- Export and diagnostics routes stream sanitized data without arbitrary paths.
- An unavailable ambient track does not make a spoken-guidance request an arbitrary
  filesystem read; audio identifiers resolve through catalog allowlists.
