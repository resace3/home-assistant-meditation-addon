# Meditation App documentation

## Start here

Open the App through Home Assistant Ingress. The three tabs are:

- **Meditate** — choose a practice, duration, and optional sound, then use the
  single Play/Pause control and synchronized breathing guide.
- **History** — review three weekly values, one seven-day chart, and recent
  session rows. Filters and exports stay secondary.
- **Settings** — set four common defaults. Open **Advanced** only for detailed
  breathing, audio, privacy, diagnostics, and Home Assistant controls.

Press **Space** while the Meditate tab background has focus to start, pause, or
resume the full session. The shortcut is ignored while interacting with a
focused input, select, slider, text area, button, link, or editable element.

## Data and backups

Detailed data lives at `/data/meditation.db` and survives App restarts/updates.
The App requests cold backups for SQLite consistency. Home Assistant Recorder
separately retains published states according to Recorder configuration; the
App never modifies Recorder tables.

Each meditation has a 39–43 second spoken British-English introduction from an
original script. It plays once; only the independently controlled ambience loops
for the full session. Speech was rendered offline with Piper and an MIT-licensed
voice trained on public-domain LibriVox recordings. The spoken WAVs retain an
MIT provenance notice and are not CC0. Original ambience and chime are CC0.

## Data removal

History deletion/clear normally soft-deletes rows. Permanent purge is a separate
confirmed action in Settings and cannot be undone. It does not purge Home
Assistant Recorder or backups. Export first if the history may be needed.

## Full guides

The public source repository contains installation, backup/update, database,
Recorder, audio-provenance, privacy, security, and troubleshooting guides:
https://github.com/resace3/home-assistant-meditation-addon

Do not put GitHub or Home Assistant tokens in App configuration or logs. Do not
modify Home Assistant `.storage`, and do not restart or uninstall Advanced SSH
& Web Terminal while deploying or troubleshooting Meditation.
