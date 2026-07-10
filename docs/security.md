# Security review

## Permission surface

`meditation/config.yaml` requests only:

- Home Assistant Ingress on internal port `8099`;
- `homeassistant_api: true` for the Core REST proxy;
- Supervisor-managed persistent `/data`.

It does **not** request host network, mapped ports, Supervisor API access,
elevated Supervisor roles, Docker API, privileged capabilities, host PID/IPC,
devices, audio hardware, or host filesystem mounts. Browser audio output does
not require the container's PulseAudio permission.

## Trust boundaries

1. Home Assistant authenticates the browser before Ingress.
2. Only requests delivered from the Supervisor Ingress source are accepted in
   production. Any user identity headers are trusted only at that boundary.
3. Same-origin browser requests use relative paths; production CORS does not
   grant another origin.
4. State changes use CSRF/trusted-source checks and typed request models.
5. The backend uses its environment token only for the internal Core proxy.
6. SQLite and downloaded exports are sensitive local data.

Direct development access exists only when an explicit environment flag is set.
The shipped App fixes that flag to `false`.

## Container hardening

- digest-pinned multi-architecture base and Node build images;
- pinned Python and npm dependency graphs;
- Node/build tools excluded from the runtime stage;
- Uvicorn runs as unprivileged user `meditation`;
- `/data` uses a restrictive umask;
- no source maps in the production frontend;
- server version header disabled;
- internal endpoint and native Docker health check;
- no public image publication workflow.

The launch script briefly starts as the container's default user only to ensure
the Supervisor-mounted `/data` is writable, then drops privileges. Home
Assistant protection mode and AppArmor remain enabled by default.

## Application controls

- Pydantic bounds settings and session requests.
- Database statements are parameterized; table/column choices are not supplied
  by requests.
- Audio resolves through catalog entries under one fixed directory; filenames
  cannot contain traversal and the server does not fetch URLs.
- Export filenames and CSV cells are controlled/sanitized.
- Session and lifecycle idempotency keys prevent repeated writes/double counts.
- Heartbeat accounting is capped and high-frequency writes are bounded.
- Error responses/logs avoid token values, headers, database rows, and private
  credential-bearing URLs.
- Security headers include CSP, `frame-ancestors` compatible with Home Assistant
  Ingress, `nosniff`, Referrer Policy, and no-store on private API data.
- Diagnostics expose counts/status rather than raw records.

## Dependency and CI controls

On pushes and pull requests CI runs:

- Ruff and pytest;
- TypeScript typecheck, ESLint, Vitest, and production build;
- YAML/metadata, Dockerfile, documentation, secret-pattern, and WAV validation;
- Docker BuildKit builds for `linux/amd64` and `linux/arm64` without pushing;
- `pip-audit`, `npm audit`, Bandit, dependency review where GitHub supports it,
  and repository-specific secret/permission/frontend static checks.

The workflows use read-only default permissions and receive no Home Assistant or
GitHub deployment token. A finding must be reviewed; suppressions require a
documented reason and expiry.

## Secrets policy

Never commit or log:

- `SUPERVISOR_TOKEN` or authorization headers;
- Home Assistant long-lived access tokens;
- GitHub personal/deploy private keys;
- credential-bearing clone URLs;
- private exported history or database files.

The custom secret scan is defense in depth, not proof that history contains no
secret. Before push, review `git diff --cached`, inspect the commit, and use a
purpose-built repository secret scanner where available.

## Residual risks

- A Home Assistant administrator or host-level attacker can access App data.
- SQLite is not separately encrypted.
- REST-published Home Assistant states may be retained in backups/Recorder after
  local history is cleared.
- Browser playback and tab scheduling vary by platform; the server cap limits
  accounting impact but cannot guarantee uninterrupted media.
- Dependency and base-image security changes after release require rebuilding.
- A local development flag weakens Ingress-only access if an operator explicitly
  enables it; never enable it in production.

Report vulnerabilities privately as described in `SECURITY.md`, without
attaching real session exports or diagnostics containing private environment
details.
