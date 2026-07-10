# Database and listening-time model

## Location and ownership

The authoritative application database is `/data/meditation.db`. `/data` is a
Supervisor-managed persistent volume, not a path baked into the container
image. The unprivileged runtime user owns this directory. Never move the
database into the source tree or write to Home Assistant's Recorder database.

SQLite uses:

- foreign-key enforcement;
- WAL journaling;
- a busy timeout for concurrent heartbeat/read traffic;
- parameterized statements;
- numbered, forward-only migrations in `schema_migrations`.

## Tables

### `meditations`

The built-in catalog: stable slug, display name, description, category, default
duration, allowlisted guidance-audio path, enabled flag, and timestamps. Startup
upserts catalog metadata by slug without deleting user session references.

### `sounds`

The allowlisted ambience catalog: stable slug, display name, relative file,
category, default volume, loop flag, license, attribution, enabled flag, and
timestamps. A request cannot supply an arbitrary filesystem path or URL.

### `user_settings`

A single validated settings row contains general, breathing, volume/fade,
retention, and Home Assistant publishing options. Database constraints mirror
the API model: active breathing phases are 1–20 seconds; optional hold/pause are
0–20 seconds; volume is bounded; and enum-like fields have explicit checks.

### `meditation_sessions`

One row per attempt, including:

- UUID and unique start-idempotency key;
- meditation and optional ambience references;
- UTC start/end and last-heartbeat timestamps;
- planned, actual listened, and paused seconds;
- completion percentage and completed flag;
- `in_progress`, `completed`, `stopped_early`, or `interrupted` status;
- current playing state and accounting timestamps;
- nullable `deleted_at` for soft deletion.

### `session_events`

An audit trail for started, heartbeat, paused, resumed, completed, stopped,
interrupted, and breathing events. An optional idempotency key is unique within
the session. `metadata_json` is validated/sanitized application metadata, not a
place for tokens, arbitrary browser storage, or audio.

No manually maintained aggregate table is used. Daily, weekly, monthly, total,
completion, and streak figures are calculated from non-deleted source rows.

## Accurate listened-time accounting

The frontend emits lifecycle requests; it does not decide the persisted total.

1. **Start:** the backend creates or returns the row for a unique start key,
   records `started`, and sets the accounting cursor.
2. **Heartbeat:** sent about every 15 seconds only while the session is playing.
   The backend adds no more than the configured cap since the prior accounted
   instant. Duplicate keys return the prior result without adding time.
3. **Pause:** accounts the final bounded active interval, then stops the cursor.
   Repeated pause requests do not add time.
4. **Resume:** opens a new interval. A repeated resume is idempotent.
5. **Stop/complete:** accounts the final active interval, closes the row, and
   derives completion percentage from actual/planned seconds.
6. **Disconnect:** after the heartbeat timeout, recovery caps the final active
   interval and marks the row `interrupted` rather than assuming full duration.

Paused wall-clock time never becomes listened time. Seek operations adjust
browser media position, not server accounting. Actual time is bounded by the
planned duration for completion calculations where appropriate.

## Timezones and streaks

Timestamps are ISO-formatted UTC. Display conversion belongs to the browser.
Day/week groupings use an explicit timezone and never overwrite source UTC.
Streaks use distinct calendar days with actual positive listening activity;
multiple sessions on one day count as one streak day.

## Retention and deletion

Normal per-session deletion and **Clear history** set `deleted_at`; those rows
leave normal history/statistics but remain recoverable in SQLite until purge.
Retention likewise soft-deletes eligible ended sessions and never truncates an
active session.

**Erase permanently** calls `POST /api/v1/sessions/purge` only after the exact
confirmation `DELETE_ALL_MEDITATION_HISTORY`. In one transaction it physically
deletes terminal session rows and their lifecycle events, and it refuses to run
while any session is active. A separate confirmed route can purge one already
soft-deleted session. Export first: purge cannot be undone and does not erase
Home Assistant Recorder rows, downloaded exports, or backups.

## Export

- `/api/v1/export.csv` supplies a spreadsheet-safe CSV representation.
- `/api/v1/export.json` supplies structured data with schema/version context.
- `/api/v1/diagnostics` contains counts and versions, not session rows.

Exports reveal behavioral history. Store them as securely as a Home Assistant
backup. Spreadsheet-leading characters in untrusted text are neutralized and
download filenames are server-controlled.

## Backup and integrity

Home Assistant App metadata requests a cold backup. Do not copy an open SQLite
main file while ignoring `-wal`/`-shm`; use a Home Assistant backup or SQLite's
supported online backup mechanism. After restore, verify startup migrations,
`PRAGMA quick_check`, counts, and a read-only history page.

Migrations are forward-only. A database upgraded by a newer App may not be
readable by an older image; restore the matching pre-upgrade backup for rollback.

## Recorder is separate

Home Assistant Recorder stores the state changes the App publishes through the
Core REST API. It does not contain normalized Meditation session rows and the
App does not query or modify it. Recorder purge, include/exclude, and retention
settings are independent of Meditation's retention setting.

Use Home Assistant History/Developer Tools for published state inspection and
the Meditation History/export APIs for authoritative session details.
