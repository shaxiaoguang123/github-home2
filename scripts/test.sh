#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON=python3; [[ -x .venv/bin/python ]] && PYTHON=.venv/bin/python
node --check frontend/src/app.js
"$PYTHON" -m pytest -q -s tests/test_api.py
if [[ "${BROWSER_TEST:-0}" == 1 ]]; then "$PYTHON" tests/smoke.py; fi
