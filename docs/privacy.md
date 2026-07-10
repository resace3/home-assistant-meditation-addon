# Privacy and data handling

## Local-first guarantee

The production App requires no external service. Browser code, API, audio,
database, and Home Assistant publishing stay on the local Home Assistant
network/device. There are no analytics, trackers, advertising identifiers, CDN
scripts, crash-reporting uploads, cloud speech services, or remote audio URLs.

## Data stored

`/data/meditation.db` may contain:

- meditation and sound selections;
- session UUIDs, start/end/heartbeat times, actual and planned durations;
- completion percentage, lifecycle status, and soft-deletion time;
- breathing/history/settings preferences;
- sanitized lifecycle metadata.

This is behavioral and routine data. It can reveal sleep, stress, or wellness
patterns even though it is not medical advice or a clinical record.

The App does not intentionally store Home Assistant passwords, long-lived
tokens, Supervisor tokens, Ingress session tokens, raw browser storage, personal
notes, microphone input, or raw Home Assistant database rows.

## Data in Home Assistant

Selected aggregate states and last-session attributes are published to Home
Assistant. Recorder may retain them under the owner's Recorder policy. Clearing
Meditation history does not retroactively purge Recorder; use supported Home
Assistant Recorder purge/retention features for that separate data store.

## Network processing

The browser communicates with the App through authenticated Supervisor Ingress.
The backend contacts only the internal Home Assistant Core REST proxy. No
arbitrary outbound URL, user-supplied URL fetch, or external webhook feature is
implemented.

Ingress request headers can identify the authenticated Home Assistant user to
the running backend. They are used only for request authorization/context and
are not written into meditation history.

## Retention and deletion

The retention setting controls eligible local ended sessions. `0` means keep
until the owner deletes. Normal delete/clear and retention actions soft-delete
rows by setting `deleted_at`; they disappear from normal history/statistics but
remain in SQLite.

Permanent erase is a separate Settings dialog requiring the exact phrase
`DELETE ALL MEDITATION HISTORY`. It transactionally deletes terminal sessions
and their lifecycle events and is blocked while a session is active. A separate
confirmed operation can purge one already soft-deleted session.

Before purging, export data if it should be retained. Permanent erase does
not erase copies already present in Home Assistant backups, downloaded exports,
browser downloads, Git-untracked development databases, or Recorder history.

## Exports and diagnostics

CSV/JSON exports contain detailed behavioral history and should be protected as
carefully as a Home Assistant backup. Diagnostics intentionally exclude:

- tokens and authorization headers;
- exact credential-bearing/private URLs;
- full session rows or notes;
- raw audio or browser storage;
- database contents.

Diagnostics include versions, architecture, Python/frontend versions, schema,
catalog/session counts, database byte size, Home Assistant connection status,
last successful publish time, and recent sanitized error categories.

## Encryption

SQLite is not encrypted separately by this project. Access control and at-rest
protection come from Home Assistant OS, filesystem permissions, physical device
security, and optional encrypted backups. Anyone with host-level/App data access
can potentially read the database. Protect backup keys and exported files.

## Audio

Spoken guidance contains offline synthetic output from the attributed Piper Cori
model; the model itself and its public-domain training recordings are not
bundled. Ambience/chime are original mathematical synthesis. No microphone,
personal voice data, telemetry marker, or runtime remote request is used. The
browser decodes every WAV locally.

## Owner checklist

- Keep Home Assistant, Supervisor, and the Meditation App updated.
- Keep behavioral exports private and never embed GitHub credentials.
- Limit Home Assistant admin accounts and protect the device physically.
- Review Recorder retention/exclusions and backup encryption.
- Delete exports after use and avoid attaching them to public bug reports.
- Use the sanitized diagnostics endpoint for support.
