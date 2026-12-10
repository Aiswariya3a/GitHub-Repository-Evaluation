#!/usr/bin/env bash
# Start the web app (after ./setup.sh). Host/port come from .env (default :5001).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if   [[ -x venv/bin/python ]];         then PY=venv/bin/python
elif [[ -x venv/Scripts/python.exe ]]; then PY=venv/Scripts/python.exe   # Git Bash on Windows
else echo "venv/ not found. Run ./setup.sh first." >&2; exit 1
fi
exec "$PY" app.py "$@"
