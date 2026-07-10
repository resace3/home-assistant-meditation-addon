#!/usr/bin/env bash
set -Eeuo pipefail

umask 077
mkdir -p /data
chown -R meditation:meditation /data

printf '%s\n' "Starting Meditation ${MEDITATION_VERSION:-unknown} on port 8099"

exec su-exec meditation:meditation \
  /opt/venv/bin/python -m uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8099 \
    --no-proxy-headers \
    --no-server-header
