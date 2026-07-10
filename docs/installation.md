# Installation and deployment

## Requirements

- Home Assistant OS or Supervised with the Apps panel
- `aarch64` or `amd64`
- enough free space to build the local image and retain backups
- a public App-store repository or a trusted workstation checkout

The repository is public and can be added directly to the Home Assistant App
store without credentials. Do not paste credentials into a repository URL,
`config.yaml`, browser storage, shell history, or logs.

## Recommended: local App archive

This method transfers only the build context and remains useful for offline or
pinned-commit installations.

### 1. Create the archive on a trusted workstation

From a verified checkout at the desired commit:

```bash
git status --short
git archive --format=tar --output=meditation-app.tar HEAD:meditation
```

Record the commit ID separately with `git rev-parse HEAD`. The archive contains
no `.git` directory or repository credentials. Transfer it through a trusted
local channel to `/share/meditation-app.tar` on Home Assistant.

### 2. Inspect the installed CLI before changing anything

In Advanced SSH & Web Terminal, inspect the commands actually supported by that
Home Assistant version:

```bash
ha --help
ha addons --help
ha store --help
```

Do not uninstall or restart **Advanced SSH & Web Terminal**. It is only the
trusted deployment console. Command names below that involve the UI are always
valid; use only CLI subcommands shown by the local help.

### 3. Stage without overwriting another App

Verify the exact paths first:

```bash
test -f /share/meditation-app.tar
test ! -e /addons/meditation
mkdir /addons/meditation
tar -xf /share/meditation-app.tar -C /addons/meditation
test -f /addons/meditation/config.yaml
```

Stop if `/addons/meditation` already exists. Never delete, move, or overwrite
an unknown `/addons` directory. For an update, follow
[backup and updates](backup-and-update.md) instead of the fresh-install commands.

### 4. Reload and install

In Home Assistant:

1. Open **Settings → Apps → App store**.
2. Choose **Reload** from the overflow menu.
3. Find **Meditation** in the Local Apps section.
4. Open it, choose **Install**, then **Start**.
5. Enable **Start on boot** and **Show in sidebar** if not already enabled by
   the App defaults. Container health is monitored through the native Docker
   `HEALTHCHECK`; current Home Assistant metadata no longer uses `watchdog`.
6. Open the sidebar item. Do not expose an external port.

The installed slug is normally `local_meditation`; discover it from the App
panel or installed CLI rather than assuming it in automation.

## Alternative: local SSH deployment

An administrator may clone this public repository to a staging directory from
Advanced SSH & Web Terminal. No GitHub credential is needed. Verify the remote
and commit before copying only the `meditation` directory.

## Custom repository URL

The minimal UI path is:

1. **Settings → Apps → App store → ⋮ → Repositories**
2. Add `https://github.com/resace3/home-assistant-meditation-addon`
3. Reload the App store and install **Meditation**

If store retrieval fails, reload the store, verify public GitHub reachability,
and use the local archive fallback. Never add a credential to App metadata.

## First-start verification

1. Confirm the App log shows the version and Uvicorn on port `8099`, without a
   token or credential.
2. Confirm the native Docker health check stays healthy. Open `/api/v1/health`
   only through the Ingress base path; port `8099` is intentionally not host-mapped.
3. Open Meditate, History, and Settings.
4. Select **Calm & Relax** and **Gentle Rain**, then start from a click/tap.
5. Press Space while focus is on the page background; confirm inhale/exhale,
   pause, and resume. Confirm Space leaves focused controls alone.
6. Pause the meditation, wait, resume, and stop. Confirm History records actual
   listened time rather than planned duration.
7. Change breathing settings, reload, then restart only the **Meditation** App;
   confirm settings and history remain.
8. Discover `sensor.meditation_*` and `binary_sensor.meditation_session_active`
   in Developer Tools → States. Verify changes during a short session.
9. Confirm the repository is **PUBLIC** so Home Assistant can install it from
   the repository URL without GitHub credentials.

Use the complete sequence in [UI reference and acceptance](ui-reference.md).

## Container-only development installation

For local development outside Supervisor, set the explicit direct-access flag
and bind only to localhost. This is not an installed production configuration:

```bash
docker build \
  --build-arg BUILD_VERSION=1.1.0 \
  --build-arg BUILD_ARCH=amd64 \
  -t meditation:local meditation

docker run --rm -p 127.0.0.1:8099:8099 \
  -e MEDITATION_ALLOW_DIRECT=true \
  -e MEDITATION_DATA_DIR=/data \
  -v meditation-dev-data:/data \
  meditation:local
```

This cannot validate Supervisor Ingress headers, App permissions, Recorder, or
Home Assistant publishing. Those claims require an actual supervised install.

## Removal

Export and back up first. Stop and uninstall Meditation in the Apps panel. If
this was a local install, verify the resolved absolute path is exactly
`/addons/meditation` before removing that folder. Home Assistant's uninstallation
and data-removal behavior can vary by Supervisor version; explicitly choose App
data removal and verify `/data` was removed before treating history as erased.
Recorder history is separate and follows Home Assistant retention/purge tools.
