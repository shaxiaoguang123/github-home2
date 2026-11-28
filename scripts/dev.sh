#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON=python3; [[ -x .venv/bin/python ]] && PYTHON=.venv/bin/python
"$PYTHON" -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 & backend=$!
trap 'kill "$backend" 2>/dev/null || true' EXIT INT TERM
npm --prefix frontend run dev
