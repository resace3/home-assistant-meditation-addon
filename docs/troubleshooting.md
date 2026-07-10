# Troubleshooting

Use evidence from the current Home Assistant version. Never guess an App CLI
command; inspect `ha --help`, `ha addons --help`, and `ha store --help` first.
Sanitize logs and diagnostics before sharing them.

## Local App does not appear

- Confirm the direct path is `/addons/meditation/config.yaml`, not
  `/addons/meditation/meditation/config.yaml`.
- Confirm `config.yaml` parses and `arch` includes the host architecture.
- In **Settings → Apps → App store**, choose **Reload**.
- Review Supervisor/App store logs for a metadata validation message.
- Run `python scripts/validate.py` in the source checkout.
- Do not edit Home Assistant `.storage` to force discovery.

## Build fails before frontend compile

- Confirm `meditation/frontend/package-lock.json` is present and consistent
  with `package.json`; the Dockerfile intentionally uses `npm ci`.
- Confirm the host can pull the digest-pinned Node and Home Assistant base images.
- Confirm enough disk and memory are available.
- Do not add deprecated `build.yaml` or rely on `BUILD_FROM`; Supervisor 2026.04+
  expects the explicit Dockerfile base.

## Build fails installing Python

- Read the first package/pip error, not only the final layer failure.
- Confirm the architecture is `amd64` or `aarch64`.
- Confirm `requirements.txt` remains pinned and available inside the build context.
- Run dependency/security CI before changing a version. Do not use an unpinned
  blanket upgrade as a production fix.

## App starts but the native health check fails

- Inspect Meditation logs for migration or bind errors.
- The process must listen on `0.0.0.0:8099`; Docker health checks request
  `/api/v1/health` internally.
- Verify `/data` is writable by the runtime user and not filled/read-only.
- A failed migration must be fixed or restored, not bypassed by deleting the DB.
- Do not restart or uninstall Advanced SSH & Web Terminal while diagnosing.

## Ingress shows 401/403 or a blank page

- Open the App from Home Assistant's sidebar rather than a remembered direct URL.
- No host port is exposed by design; `http://host:8099` should not work.
- Clear only site cache if an old frontend bundle is being served, then reopen
  through the current Ingress link.
- Inspect browser console/network paths. Requests must retain the generated
  Ingress prefix and stay same-origin.
- Local development requires `MEDITATION_ALLOW_DIRECT=true`; production fixes
  must not enable that flag.

## Audio does not start

- Browsers require a click/tap user gesture for audio. Use Play; an automatic
  session restore must not silently bypass autoplay policy.
- Confirm spoken-guidance and ambience sliders are above zero and mute is off.
- Try the sound Preview button in Settings.
- Confirm the WAV request succeeds beneath the Ingress prefix and has a WAV
  content type. Do not replace it with a direct filesystem path.
- iOS/browser power-saving can pause background media; actual time will stop or
  become interrupted rather than count indefinitely.

## An ambience loop clicks

Run `python scripts/validate.py --audio-only`. Original ambience is generated
with integer-cycle Fourier components and a small loop-boundary delta. If a
replacement is used, edit/crossfade it at the loop boundary and update its
license, manifest hash, and tests.

## Space scrolls the page or does nothing

- Space is handled only on the Meditate tab.
- A focused input, select, button, slider, text area, or editable element keeps
  standard browser behavior. Move focus to the page background for the shortcut.
- Screen-reader browse/forms mode may change key routing; the on-screen button
  and tappable breathing circle provide the equivalent action.
- Confirm no modifier key is held and inspect the frontend keyboard test.

## Listened time is lower than expected

This is usually safe behavior. Only playing intervals evidenced by bounded
heartbeats count. Pauses, lost connections beyond the cap, autoplay failures,
and closed Ingress panels do not count. Inspect session details/events; do not
manually edit the total.

## A session remains in progress

The backend recovers stale sessions after the configured heartbeat timeout.
Reload History or restart only Meditation to run recovery. It should become
`interrupted` with a bounded final interval, not `completed` for planned time.

## History/settings disappear after update

- Confirm the App slug did not change; App data is keyed to the installed App.
- Confirm the deployment replaced source/image rather than installing a second
  differently named local App.
- Stop and restore the pre-update Home Assistant backup. Do not initialize a new
  database over the old path or copy database files while running.

## Home Assistant states are absent

- Enable Home Assistant entities in Meditation Settings.
- Inspect sanitized diagnostics for Core connection and last publish result.
- Confirm `homeassistant_api: true` is in the installed metadata and the App was
  rebuilt/reinstalled after a metadata change.
- Search actual states for `meditation`; REST-published states may not be entity
  registry entries.
- Never expose/print `SUPERVISOR_TOKEN` while testing.

## States exist but History is empty

- Check Recorder integration health and include/exclude filters.
- Wait for a state change; Recorder cannot create past rows retroactively.
- Avoid treating event-bus events as Recorder state history.
- Do not modify the Recorder database. Use supported Home Assistant purge,
  retention, and SQL tools.

## Export spreadsheet warning

Open exports only from the authenticated App and treat them as private. The
server neutralizes formula-leading text, but spreadsheet applications may still
warn about downloaded files. Verify the filename and source; do not disable
global spreadsheet security controls.

## Useful sanitized evidence

- App version and architecture
- health status and schema version
- table counts and DB byte size (not rows)
- frontend build version
- Home Assistant connected/disconnected state and last successful publish time
- recent sanitized error category
- relevant App log lines with tokens/URLs/user data removed

Download `/api/v1/diagnostics` through Ingress rather than sharing the database.
