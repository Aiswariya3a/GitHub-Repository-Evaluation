#!/usr/bin/env bash
# Everyday tasks (after ./setup.sh): doctor, backup, restore, test.
#   ./manage.sh doctor
#   ./manage.sh backup                 -> backups/repo-eval-<date>.tar.gz
#   ./manage.sh restore <file>.tar.gz
#   ./manage.sh test [--e2e]
# Works on Linux, macOS and Git Bash on Windows. Help: ./manage.sh --help
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if   [[ -x venv/bin/python ]];         then PY=venv/bin/python
elif [[ -x venv/Scripts/python.exe ]]; then PY=venv/Scripts/python.exe   # Git Bash on Windows
else echo "venv/ not found. Run ./setup.sh first." >&2; exit 1
fi
exec "$PY" scripts/manage.py "$@"
