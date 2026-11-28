#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON=python3
[[ -x .venv/bin/python ]] && PYTHON=.venv/bin/python
[[ -f frontend/dist/index.html || -f frontend/public/vendor/react.js ]] || { echo 'Run scripts/bootstrap.sh or scripts/offline-assets.sh first.'; exit 1; }
exec "$PYTHON" -m uvicorn backend.main:app --host 127.0.0.1 --port "${PORT:-8000}"
