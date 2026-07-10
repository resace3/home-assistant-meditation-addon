# Home Assistant states, events, and Recorder

## Connection method

`homeassistant_api: true` grants the container server-side access to the Core
REST proxy at `http://supervisor/core/api`. Home Assistant provides a short-lived
Supervisor token in the container environment. The publisher reads it only in
the backend and sends it only to the internal proxy. It is never returned in an
API response, diagnostic, log, frontend bundle, database field, or export.

The App does not need `hassio_api`, a Supervisor role, MQTT, host networking, a
long-lived access token, or Home Assistant configuration-file changes.

## Stable state IDs

| ID | Typical state | Key attributes |
| --- | --- | --- |
| `sensor.meditation_total_minutes_today` | decimal minutes | unit `min`, friendly name, total-increasing state class |
| `sensor.meditation_total_minutes_week` | decimal minutes | unit `min`, friendly name, total-increasing state class |
| `sensor.meditation_sessions_today` | integer | unit `sessions`, total-increasing state class |
| `sensor.meditation_sessions_week` | integer | unit `sessions`, total-increasing state class |
| `sensor.meditation_current_streak` | integer days | unit `d`, friendly name |
| `sensor.meditation_longest_streak` | integer days | unit `d`, friendly name |
| `sensor.meditation_last_session_duration` | decimal minutes | last-session identifiers/timing/status |
| `sensor.meditation_last_session_name` | meditation name | sanitized last-session attributes |
| `binary_sensor.meditation_session_active` | `on` / `off` | session UUID while in progress; remains `on` when paused until the session ends |
| `sensor.meditation_current_phase` | `inhale`, `hold`, `exhale`, `pause`, or `idle` | remaining phase seconds where available |

Last-session attributes can include session UUID, meditation, UTC start/end,
planned/listened seconds, completion percentage, ambience, and status. They do
not include database paths, token values, raw event rows, or user notes.

Today/week counters use Home Assistant's `total_increasing` semantics. Home
Assistant permits a positive accumulated total to reset periodically; Recorder
treats the decrease at the day/week boundary as the start of a new accumulation
cycle. Streak and last-session duration are instantaneous measurements instead.

REST-created states participate in the Home Assistant state machine but are not
automatically entity-registry entries from a custom integration. Discover the
actual IDs in **Developer Tools → States**; do not create duplicate helpers with
the same purpose.

## Events

When enabled in Meditation Settings, lifecycle transitions fire:

| Event | When |
| --- | --- |
| `meditation_session_started` | after an idempotent session start succeeds |
| `meditation_session_paused` | on the playing-to-paused transition |
| `meditation_session_resumed` | on the paused-to-playing transition |
| `meditation_session_completed` | after a completed terminal transition |
| `meditation_session_stopped` | after an early-stop terminal transition |
| `meditation_breathing_phase_changed` | optional, once per phase transition rather than every countdown tick |

Consumers should treat events as notifications, not the authoritative history.
SQLite remains authoritative if Home Assistant is temporarily unavailable.

## Recorder behavior

Recorder observes Home Assistant state-machine changes. If the Meditation IDs
are not excluded, it can retain states and selected attributes according to the
owner's Recorder retention and purge settings. To verify:

1. Open Developer Tools → States and search `meditation`.
2. Run a short session and observe active, phase, and counter changes.
3. Open Home Assistant History after Recorder has processed the changes.
4. Check Recorder include/exclude rules if no history appears.
5. Inspect sanitized Meditation diagnostics for the last publish attempt.

Do not open or edit Recorder's SQLite/MariaDB/PostgreSQL tables from the App.
Recorder data and `/data/meditation.db` have different schemas and retention.

## Optional dashboard

Create a dashboard only after discovering the actual states and confirming an
appropriate one does not already exist. A minimal card can show active session,
current phase, minutes today/week, streak, last session, and a navigation link
to the Ingress panel. No helper or automation is required for core operation.

## Failure behavior

Publishing is best-effort and bounded by timeouts. A Core API outage must not
discard or duplicate a Meditation session. The App stores connection status,
last successful publish time, and a sanitized error category for diagnostics,
then retries on a later meaningful update rather than flooding the event bus.
