#!/usr/bin/with-contenv bash
set -Eeuo pipefail

umask 077
mkdir -p /data
chown -R meditation:meditation /data

printf '%s\n' "Starting Meditation ${MEDITATION_VERSION:-1.1.0} on port 8099"

exec su-exec meditation:meditation \
  /opt/venv/bin/python -m uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8099 \
    --no-proxy-headers \
    --no-server-header
