#!/usr/bin/env bash
# One command: create a virtualenv, install deps, make sample images if missing, start the app on http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] && { set -a; . ./.env; set +a; }
if [ ! -d .venv ]; then python3 -m venv .venv; fi
PY=.venv/bin/python
$PY -m pip install -q -r requirements.txt
[ -f web/samples/fashion-corner_baseline.jpg ] || $PY scripts/make_sample_images.py
HOST="${HOST:-127.0.0.1}"
case "$HOST" in
  127.0.0.1|localhost|::1) ;;
  *) echo "WARNING: binding to $HOST. This prototype has no login: anyone who can reach it can use your AI key quota and approve claims." >&2 ;;
esac
exec $PY -m uvicorn app.main:app_factory --factory --host "$HOST" --port "${PORT:-8000}"
