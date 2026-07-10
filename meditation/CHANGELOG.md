# Changelog

## 1.1.0 - 2026-07-10

- Redesigned Meditate around one calm surface and one dominant Play/Pause action.
- Added three-to-twenty-minute presets, a simplified sound picker, synchronized breathing, and Space keyboard control.
- Reduced History to three weekly values, one seven-day chart, and responsive session rows.
- Reduced Settings to four essentials with compatibility, data, and integration controls under Advanced.
- Preserved the existing SQLite schema, session recovery, exports, audio assets, and Home Assistant entities.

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
