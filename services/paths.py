"""Filesystem locations used by the app, independent of the working directory.

Runtime data (clones, snapshots, per-step evaluation output) lives under
DATA_DIR, which defaults to the project root and can be pointed elsewhere
(e.g. a Docker volume) with the DATA_DIR environment variable.
"""
from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXTENSIONS_CONFIG = PROJECT_ROOT / "config" / "extensions.json"


def data_dir() -> Path:
    value = os.getenv("DATA_DIR", "").strip()
    if not value:
        return PROJECT_ROOT
    path = Path(value).expanduser()
    # A relative DATA_DIR (e.g. "data") is relative to the project, not to wherever the app was started from.
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def repos_dir() -> Path:
    return data_dir() / "repos"


def force_rmtree(path: str | os.PathLike) -> None:
    """Remove a directory tree on any OS.

    Git marks pack files read-only, which makes shutil.rmtree fail on Windows;
    clear the read-only bit and retry instead of shelling out to rmdir.
    """
    def _retry(func, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass

    if os.path.exists(path):
        try:
            shutil.rmtree(path, onexc=_retry)          # Python 3.12+
        except TypeError:
            shutil.rmtree(path, onerror=_retry)        # Python 3.11
