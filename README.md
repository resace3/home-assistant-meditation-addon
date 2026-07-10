# Home Assistant Meditation App

A privacy-preserving, local-first Home Assistant App (formerly called an add-on) for
spoken guided meditations, independently mixed relaxing sounds, breathing
practice, accurate listening-time history, and Home Assistant activity states.

> **Keyboard shortcut — Space**
>
> While the **Meditate** tab is active, press **Space** to start or pause the
> breathing guide. The shortcut is ignored while focus is on an input, select,
> button, slider, text area, or editable element. On touch devices, tap the
> breathing circle instead.

![Three-tab product reference showing Meditate, History, and Settings](docs/reference-ui.png)

The image above is the supplied product reference, not a screenshot of an
installed instance. The application implements the layout as a responsive,
accessible interface rather than embedding the image.

![Meditation App running through Home Assistant Ingress](docs/screenshots/meditate-desktop.png)

The screenshot above is the verified `aarch64` build running on Home Assistant
Green through Ingress.

## Features

- **Meditate:** five meditation choices, separate spoken-guidance and ambience
  players, progress and actual elapsed time, play/pause/resume/stop/restart,
  ±15-second seeking, mute, volume, and optional end chime.
- **Breathing:** configurable inhale, hold, exhale, and pause phases; smooth
  animation; phase countdown; Space/tap control; reduced-motion support.
- **History:** actual listened time, completion percentage, status, filters,
  details, soft deletion, pagination, CSV/JSON export, summaries, and charts.
- **Settings:** general, breathing, sound, retention/privacy, and Home Assistant
  publishing controls stored in SQLite.
- **Reliability:** server-authoritative heartbeats, idempotency keys, bounded
  disconnected time, abandoned-session recovery, UTC storage, and migrations.
- **Home Assistant:** stable state IDs and optional lifecycle events published
  server-side through the Home Assistant Core REST proxy.
- **Local media:** five spoken British-English guidance tracks from original
  scripts, five original seamless ambience loops, and one original chime; no
  runtime cloud audio service.
- **Responsive and accessible:** keyboard navigation, visible focus, semantic
  controls, approximately 44-pixel touch targets, text chart summaries, and
  narrow-screen layouts.

## Architecture

```mermaid
flowchart LR
  B["Ingress browser UI"] -->|"same-origin /api/v1"| F["FastAPI + Uvicorn"]
  F -->|"migrations and transactions"| S["/data/meditation.db"]
  B -->|"browser audio"| A["bundled WAV assets"]
  F -->|"SUPERVISOR_TOKEN, server only"| H["Home Assistant Core REST proxy"]
  H --> R["Recorder state history"]
```

The React/TypeScript frontend is compiled into the FastAPI static directory.
The browser uses relative URLs so it works beneath an arbitrary Ingress prefix.
Uvicorn listens internally on port `8099`; no host port, host network, or host
filesystem mount is requested. Detailed rows remain in `/data/meditation.db`.

See [architecture](docs/architecture.md) and [database design](docs/database.md).

## Installation

Supported architectures: `aarch64` (including Home Assistant Green) and
`amd64`. Home Assistant OS or a supervised installation with Apps support is
required.

This repository is public, so the recommended deployment is through the Home
Assistant App store:

1. Open **Settings → Apps → App store → ⋮ → Repositories**.
2. Add `https://github.com/resace3/home-assistant-meditation-addon`.
3. Reload the store, install **Meditation**, start it, enable **Show in sidebar**,
   and open it through Ingress.

For an offline or pinned deployment, install it as a **local App**:

1. From a trusted checkout, package only the `meditation` directory.
2. Transfer it securely to the Home Assistant host as `/addons/meditation`.
3. In **Settings → Apps → App store**, choose **Reload** from the overflow menu.
4. Install the local **Meditation** App, start it, enable **Show in sidebar**,
   and open it through Ingress.

Never place a personal access token in `config.yaml`, source, browser storage,
logs, or an archive. Do not modify Home Assistant `.storage` files. Detailed
archive, SSH deploy-key, update, and validation procedures are in
[installation](docs/installation.md).

Never place a personal access token in Home Assistant metadata. Public store
installation and local archive installation require no GitHub credential.

## Backup, restore, and updating

`/data` is Home Assistant-managed persistent App storage. `backup: cold` asks
Home Assistant to stop this App for a consistent SQLite backup. Create a Home
Assistant backup before each update and include Meditation App data.

Updates replace application files and bundled audio but do not delete `/data`.
Database migrations are forward-only and run at startup. Restore the App and
its data from the same backup together; do not copy only `meditation.db` while
the App is running. See [backup and updates](docs/backup-and-update.md).

## Database and Home Assistant Recorder

There are two deliberately separate stores:

- `/data/meditation.db` contains detailed sessions, lifecycle events,
  settings, meditations, and sound metadata. SQLite WAL mode and forward-only
  migrations preserve data across restarts and upgrades.
- Home Assistant's Recorder database retains state changes and selected
  attributes for the exposed state IDs, subject to the user's Recorder include,
  exclude, purge, and retention configuration.

The App never opens or modifies Home Assistant's Recorder database. It publishes
through the supported Core REST proxy at `http://supervisor/core/api`; the
Supervisor token stays inside the server process. Users can inspect the states
through Home Assistant History, Developer Tools, Statistics-compatible views
where supported, and SQL tools configured by the Home Assistant owner.

### Published state IDs

| State ID | Unit/type | Meaning |
| --- | --- | --- |
| `sensor.meditation_total_minutes_today` | min | Actual active listening minutes since local midnight |
| `sensor.meditation_total_minutes_week` | min | Actual active listening minutes in the current local week |
| `sensor.meditation_sessions_today` | sessions | Sessions started today |
| `sensor.meditation_sessions_week` | sessions | Sessions started this week |
| `sensor.meditation_current_streak` | days | Current run of calendar days with listening activity |
| `sensor.meditation_longest_streak` | days | Longest recorded run of active days |
| `sensor.meditation_last_session_duration` | min | Actual duration of the most recent ended session |
| `sensor.meditation_last_session_name` | text | Name and sanitized attributes for the most recent session |
| `binary_sensor.meditation_session_active` | on/off | Whether a session exists and has not ended; it stays on while paused |
| `sensor.meditation_current_phase` | text | Current breathing phase or `idle` |

These REST-published states are stable Home Assistant states, but they are not
automatically entity-registry entries created by a custom integration. Recorder
history depends on Recorder configuration. See
[Home Assistant integration](docs/home-assistant.md).

### Events

When event publishing is enabled, the backend can fire:

- `meditation_session_started`
- `meditation_session_paused`
- `meditation_session_resumed`
- `meditation_session_completed`
- `meditation_session_stopped`
- `meditation_breathing_phase_changed` (optional and rate-limited to phase changes)

Events carry identifiers and timing metadata, never the Supervisor token or raw
database rows.

## Controls

| Input | Result |
| --- | --- |
| Space on the Meditate page background | Start, pause, or resume breathing; prevents page scroll |
| Space while a control has focus | Normal browser/control behavior; breathing is untouched |
| Tap/click breathing circle | Same breathing toggle as Space |
| Play/pause | Start only after the required browser user gesture; preserve position |
| Stop/finish | Stop both audio layers and record only actual listening time |
| ±15 seconds | Seek the spoken guidance without double-counting listening time |
| Voice / sound sliders | Independently mix one-time spoken guidance and looping ambience |

Closing the panel prevents indefinite counting: heartbeat accounting is capped,
and stale active sessions are marked interrupted. Reopening can offer recovery
when automatic resume is enabled.

## Audio licensing

The five spoken tracks use original 99–107 word scripts rendered offline with
Piper 1.4.2 and the MIT-licensed `en_GB-cori-medium` model, whose model card
identifies public-domain LibriVox training recordings. They play once at the
start of a session while ambience continues looping. Keep the bundled MIT
provenance notice when redistributing them; they are not CC0. The five
mathematically generated ambience loops and chime are separately dedicated CC0
1.0. Exact source, pace, hashes, and reproduction steps are in
[audio assets](docs/audio-assets.md) and
[`audio/LICENSE.md`](meditation/app/static/audio/LICENSE.md).

## Privacy and security

- History, settings, and media stay on the Home Assistant device.
- No analytics, ads, CDN scripts, arbitrary URL fetching, or cloud dependency.
- The Ingress port is not mapped to the host. Direct access is rejected in the
  production profile; only Supervisor Ingress traffic is accepted.
- `homeassistant_api: true` is the sole elevated App permission. Supervisor API,
  Docker, host network, devices, privileged capabilities, and host mounts are
  not requested.
- Uvicorn drops to the unprivileged `meditation` user after preparing `/data`.
- Exports and backups contain behavioral history and must be protected. SQLite
  is not separately encrypted; rely on Home Assistant host and backup security.

See [privacy](docs/privacy.md) and [security](docs/security.md).

## Development

Prerequisites: Python 3.13, Node.js 22, npm, and (for a container build) Docker
with BuildKit. Dependencies are pinned in `meditation/requirements.txt` and the
frontend lockfile.

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r meditation/requirements.txt -r tests/backend/requirements.txt \
  ruff==0.15.21 PyYAML==6.0.3

cd meditation/frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
cd ../..

pytest -q tests/backend
python scripts/validate.py
```

On PowerShell, activate with `.venv\Scripts\Activate.ps1`. For local backend
development set `MEDITATION_ALLOW_DIRECT=true` and use a disposable data path;
never enable direct mode in the installed App.

```powershell
$env:MEDITATION_ALLOW_DIRECT = "true"
$env:MEDITATION_DATA_DIR = "$PWD\data"
python -m uvicorn app.main:app --app-dir meditation --host 127.0.0.1 --port 8099
```

Build the same context used by Home Assistant:

```bash
docker build --build-arg BUILD_VERSION=1.0.1 --build-arg BUILD_ARCH=amd64 \
  -t meditation:local meditation
```

The CI workflows run Python lint/tests, TypeScript type/lint/tests, metadata and
asset validation, multi-architecture container builds, dependency audits, and
basic secret/static security scans. CI never publishes an image.

## Uninstallation and data removal

1. Export history if it should be retained.
2. Create a Home Assistant backup if future restoration might be needed.
3. Stop and uninstall **Meditation** through **Settings → Apps**.
4. For a local install, remove `/addons/meditation` only after confirming the
   exact path. Do not remove or overwrite any other `/addons` directory.
5. Within Settings, ordinary clear/delete actions soft-delete history. The
   separately confirmed permanent purge physically removes eligible rows.
6. Use Home Assistant's App data removal option if permanent removal of the
   entire `/data/meditation.db` is intended. Uninstall behavior can vary by
   Supervisor version, so verify App data is deleted before treating it as erased.

Clearing history in Settings affects session history, not Home Assistant
Recorder rows already retained. Manage those through Home Assistant Recorder's
supported purge/retention tools, never by editing its database directly.

## Troubleshooting

Start with the App log and `/api/v1/health` through Ingress. Common causes are a
stale App store cache, unsupported architecture, browser autoplay restrictions,
focused controls intercepting Space normally, Recorder exclusions, or a failed
frontend build. Follow [troubleshooting](docs/troubleshooting.md) for safe,
version-aware checks and sanitized diagnostics.

## Repository map

- `meditation/` — Home Assistant App metadata, container, backend, frontend, and media
- `tests/` — backend behavior and integration-mocking tests
- `docs/` — architecture, deployment, data, privacy, security, UI, and operations
- `scripts/` — validation, test wrappers, branding, and reproducible audio generation
- `.github/workflows/` — test, build, and security CI (no publication)

Code and spoken guidance use the MIT/provenance terms described above. Original
ambience and chime use the separate CC0 dedication.
