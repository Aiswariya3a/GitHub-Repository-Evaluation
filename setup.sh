#!/usr/bin/env bash
# Local setup for Linux and macOS (Windows: use setup.cmd).
# Finds or installs Python 3.11+, then hands over to scripts/bootstrap.py,
# which does the rest the same way on every OS. Options: ./setup.sh --help
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

has() { command -v "$1" >/dev/null 2>&1; }

find_python() {
  local c
  for c in python3.13 python3.12 python3.11 python3 python; do
    if has "$c" && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
      echo "$c"; return 0
    fi
  done
  return 1
}

PY=$(find_python || true)
if [[ -z $PY ]]; then
  echo "Python 3.11+ was not found."
  SUDO=""; [[ $(id -u) -ne 0 ]] && has sudo && SUDO=sudo
  if [[ " $* " != *" --yes "* && " $* " != *" -y "* ]]; then
    read -r -p "Install Python 3.12 with your package manager? [y/N] " reply || reply=n
    [[ $reply =~ ^[Yy] ]] || { echo "Install Python 3.11+ and re-run."; exit 1; }
  fi
  if   has brew;    then brew install python@3.12
  elif has apt-get; then $SUDO apt-get update -qq && $SUDO apt-get install -y python3 python3-venv python3-pip
  elif has dnf;     then $SUDO dnf install -y python3.12 || $SUDO dnf install -y python3
  elif has pacman;  then $SUDO pacman -S --noconfirm --needed python
  else echo "No supported package manager found. Install Python 3.11+ from https://www.python.org and re-run."; exit 1
  fi
  hash -r
  PY=$(find_python || true)
  [[ -n $PY ]] || { echo "Python 3.11+ still not found (your distro's python3 may be older; install python3.11+)."; exit 1; }
fi

# Debian/Ubuntu ship venv separately.
if ! "$PY" -c 'import venv, ensurepip' 2>/dev/null && has apt-get; then
  echo "Installing python3-venv ..."
  SUDO=""; [[ $(id -u) -ne 0 ]] && has sudo && SUDO=sudo
  $SUDO apt-get install -y python3-venv
fi

exec "$PY" scripts/bootstrap.py "$@"
