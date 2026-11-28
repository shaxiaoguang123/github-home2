#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v python3 >/dev/null; command -v npm >/dev/null; command -v tesseract >/dev/null || { echo 'Install Tesseract and chi_sim/eng language packs first.'; exit 1; }
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend run typecheck
npm --prefix frontend run build
printf '\nRun: bash scripts/start.sh\n'
