# Development and verification

## Toolchain

- Python 3.13
- Node.js 22 and npm
- Docker BuildKit for the production image
- optional Pillow only to regenerate committed branding PNGs

Use a disposable development database. Production direct access is disabled.

## Backend

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r meditation/requirements.txt -r tests/backend/requirements.txt
pytest -q tests/backend
```

Run locally:

```bash
export MEDITATION_ALLOW_DIRECT=true
export MEDITATION_DATA_DIR="$PWD/data"
python -m uvicorn app.main:app --app-dir meditation --host 127.0.0.1 --port 8099
```

Windows PowerShell uses `.venv\Scripts\Activate.ps1` and `$env:NAME = "value"`.

## Frontend

```bash
cd meditation/frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

Vite's development proxy targets the localhost backend. Production output is
relative and goes to `frontend/dist`; the Dockerfile overlays that directory on
the backend static/audio tree. A frontend build must never delete
`app/static/audio`.

## Versioned API

The implementation exposes these same-origin routes beneath the Ingress prefix:

- `GET /api/v1/health`
- `GET /api/v1/meditations`
- `GET /api/v1/sounds`
- `GET, PUT /api/v1/settings`
- `POST, GET /api/v1/sessions`
- `GET /api/v1/sessions/{session_uuid}`
- `POST .../{session_uuid}/heartbeat|pause|resume|stop|complete`
- `GET /api/v1/stats`
- `GET /api/v1/export.csv`
- `GET /api/v1/export.json`
- `GET /api/v1/diagnostics`

Request/response schemas reject unknown or out-of-range input where practical.
Lifecycle clients send idempotency keys. Do not add a generic file, URL proxy,
SQL, log-tail, or environment endpoint.

## Generated artifacts

```bash
python -m pip install piper-tts==1.4.2
python scripts/generate_audio.py --download-voice
python scripts/generate_brand_assets.py
python scripts/validate.py
```

Spoken audio regeneration uses development-only Piper and a pinned MIT voice;
the generator verifies model hashes and does not copy the model into the image.
Ambience/chime use the standard library. Branding regeneration requires Pillow.
Neither development dependency is installed in the container. Listen to speech,
review binary diffs, update manifests, and run validation before commit.

## Container

```bash
docker build \
  --build-arg BUILD_VERSION=1.1.0 \
  --build-arg BUILD_ARCH=amd64 \
  --tag meditation:local \
  meditation
```

The build context is `meditation`, not repository root. Do not introduce
`build.yaml`; current Home Assistant uses the explicit pinned Dockerfile base.

## Full local checks

On a POSIX shell:

```bash
./scripts/validate.sh
./scripts/test.sh
```

On Windows or CI, call the underlying Python/npm commands. Validation checks
metadata, required files, locks/pins, Docker labels/base digests, LF launch
scripts, audio, docs, forbidden secrets, and dangerous packaging regressions.

## Claims and evidence

Unit tests can prove deterministic logic, API validation, migrations, and mocked
Home Assistant calls. They cannot prove actual Supervisor installation, Ingress
headers, browser autoplay on a target phone, Recorder retention, or GitHub
visibility. Record those separately during installed acceptance and report any
tooling boundary honestly.
