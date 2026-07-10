# Changelog

## 1.0.1 - 2026-07-10

- Fixed s6 environment propagation so the server receives `SUPERVISOR_TOKEN`
  and can publish the documented Home Assistant states and events.
- Updated App metadata for the current Home Assistant linter and native Docker
  health checks.
- Updated public-repository installation and security documentation.

## 1.0.0 - 2026-07-10

- Initial public, local-first Home Assistant Meditation App.
- Added Meditate, History, and Settings experiences.
- Added server-authoritative listening time, SQLite migrations, exports, and diagnostics.
- Added optional Home Assistant states/events through the Core REST proxy.
- Added MIT-attributed spoken guidance from original scripts, plus CC0 ambience loops and end chime.
