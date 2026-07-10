# syntax=docker/dockerfile:1.7

FROM node:22.17.0-alpine3.22@sha256:fc3e945f920b7e3000cd1af86c4ae406ec70c72f328b667baf0f3a8910d69eed AS frontend-build

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ghcr.io/home-assistant/base:3.23@sha256:445077433f08d1e352285ff22ee2594f6b93ac3260dcf84433c79cd849a946a0

ARG BUILD_VERSION="dev"
ARG BUILD_ARCH="local"

LABEL \
  io.hass.version="${BUILD_VERSION}" \
  io.hass.type="app" \
  io.hass.arch="${BUILD_ARCH}" \
  org.opencontainers.image.title="Home Assistant Meditation App" \
  org.opencontainers.image.description="Private, local-first guided meditation for Home Assistant" \
  org.opencontainers.image.source="https://github.com/resace3/home-assistant-meditation-addon" \
  org.opencontainers.image.licenses="MIT" \
  org.opencontainers.image.version="${BUILD_VERSION}"

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONPATH="/" \
    MEDITATION_DATA_DIR="/data" \
    MEDITATION_STATIC_DIR="/app/static" \
    MEDITATION_AUDIO_DIR="/app/static/audio" \
    MEDITATION_VERSION="${BUILD_VERSION}" \
    MEDITATION_FRONTEND_VERSION="${BUILD_VERSION}" \
    PYTHONDONTWRITEBYTECODE="1" \
    PYTHONUNBUFFERED="1"

WORKDIR /

COPY requirements.txt /tmp/requirements.txt
RUN apk add --no-cache python3 py3-pip su-exec \
    && python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check --requirement /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt \
    && addgroup -S meditation \
    && adduser -S -D -H -G meditation meditation

COPY app /app
COPY --from=frontend-build /frontend/dist/ /app/static/
COPY run.sh /run.sh

RUN chmod 0755 /run.sh \
    && find /app -type d -exec chmod 0755 {} + \
    && find /app -type f -exec chmod 0644 {} +

EXPOSE 8099

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD wget -q -T 4 -O - http://127.0.0.1:8099/api/v1/health >/dev/null || exit 1

CMD ["/run.sh"]
