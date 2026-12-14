#!/usr/bin/env bash
# One command: install deps, make sample images if missing, start the app on http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] && { set -a; . ./.env; set +a; }
python3 -m pip install -q -r requirements.txt
[ -f web/samples/fashion-corner_baseline.jpg ] || python3 scripts/make_sample_images.py
exec python3 -m uvicorn app.main:app_factory --factory --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
