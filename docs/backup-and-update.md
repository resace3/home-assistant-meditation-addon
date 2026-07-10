# Backup, restore, and updates

## What persists

Home Assistant mounts App data at `/data`. Meditation stores the SQLite database
there; container files, compiled frontend, and bundled audio are immutable image
content. Rebuilding or updating the App should replace only the image/source and
preserve `/data`.

`backup: cold` asks Home Assistant to stop Meditation while backing up its data.
This avoids an archive containing `meditation.db` without the matching WAL.

## Before an update

1. Export CSV/JSON if human-readable history is needed outside a restore.
2. In Home Assistant, create a backup that includes the Meditation App and its
   App data. Protect/encrypt the backup according to site policy.
3. Record the installed Meditation version and source commit.
4. Check release notes for schema changes and minimum Home Assistant version.
5. Verify there is adequate free space for the build and backup.

Do not stop, restart, uninstall, or change **Advanced SSH & Web Terminal** as
part of a Meditation update.

## Updating a local App safely

Create `meditation-app.tar` from the desired verified commit as described in
[installation](installation.md). Transfer it to `/share`, then work in a new
staging folder:

```bash
rm -rf /addons/meditation.new
mkdir /addons/meditation.new
tar -xf /share/meditation-app.tar -C /addons/meditation.new
test -f /addons/meditation.new/config.yaml
```

The first command is safe only after confirming the literal path is exactly
`/addons/meditation.new`; never construct recursive deletion paths from
untrusted input.

Stop only Meditation through the Apps UI. Verify these exact directories, then
swap source folders atomically on the same filesystem:

```bash
test -d /addons/meditation
test -d /addons/meditation.new
mv /addons/meditation /addons/meditation.old
mv /addons/meditation.new /addons/meditation
```

Reload the App store, rebuild/update, start Meditation, and validate health,
Ingress, history, settings, audio, and Home Assistant publishing. After a full
validation and a retained Home Assistant backup, remove the exact
`/addons/meditation.old` source folder. This source folder is not `/data`.

Use CLI equivalents only after `ha --help`, `ha addons --help`, and
`ha store --help` show the commands supported by the installed version.

## Database migration

Startup creates `schema_migrations` if needed and runs each new migration once
inside a transaction. Seeds are upserted and session/settings rows are retained.
If a migration fails:

- leave the failed App stopped;
- keep logs but redact environment/authorization values;
- do not delete or recreate the database;
- restore the complete matching backup or fix-forward with a reviewed migration.

Migrations are forward-only. Copying an older source tree over a newer database
is not a supported rollback. Restore the pre-update App and App-data backup
together.

## Restore

1. Stop Meditation only.
2. Restore the Home Assistant backup containing both the App and App data.
3. Start Meditation and wait for health.
4. Verify database schema version, integrity status, counts, settings, latest
   history row, and audio catalog through the UI/diagnostics.
5. Verify the Home Assistant state publisher reconnects. Recorder history that
   predates restore remains subject to the Home Assistant database/backup used.

Do not live-copy a lone `meditation.db` while the App is running. If an expert
uses SQLite's online backup API, include and validate all relevant database state.

## Backup privacy

Backups can contain detailed wellness routines and Home Assistant-published
attributes. Keep them encrypted, restrict access, avoid public support uploads,
and delete temporary extracted copies. Deleting current history does not erase
older backups.
