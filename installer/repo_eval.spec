# PyInstaller recipe for the desktop app. Built by installer/build.py; don't run it directly.
# -*- mode: python -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
BUILD = Path(os.environ["REPOEVAL_BUILD_DIR"])

datas = [
    (str(ROOT / "templates"), "templates"),
    (str(ROOT / "static"), "static"),
    (str(ROOT / "config" / "extensions.json"), "config"),
]
datas += [(str(p), "database") for p in (ROOT / "database").glob("*.sql")]
datas += collect_data_files("reportlab")
binaries, hidden = [], []
for package in ("psycopg_binary", "webview"):
    d, b, h = collect_all(package)
    datas, binaries, hidden = datas + d, binaries + b, hidden + h
for package in ("uvicorn", "controllers", "services", "repositories", "models", "database"):
    hidden += collect_submodules(package)
hidden += ["app", "pdf_gen", "openpyxl", "flask_login", "asgiref.wsgi", "pypdf"]
hidden += collect_submodules("pypdf")

a = Analysis(
    [str(ROOT / "installer" / "launcher.py")],
    pathex=[str(ROOT)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    excludes=["pytest", "_pytest", "tkinter", "PyInstaller"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RepoEval", console=False,
          icon=str(BUILD / "icon.ico"))
COLLECT(exe, a.binaries, a.datas, name="RepoEval")
