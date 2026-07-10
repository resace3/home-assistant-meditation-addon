#!/usr/bin/env bash
set -Eeuo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}"

python -m ruff check meditation/app tests/backend scripts
python -m pytest -q tests/backend

cd meditation/frontend
npm ci --no-audit --no-fund
npm run typecheck
npm run lint
npm test
npm run build
