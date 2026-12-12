"""Build the Windows installer: installer/output/RepoEval-Setup-<version>.exe

    installer\\build.cmd            (or: venv\\Scripts\\python installer\\build.py)

Steps: installs the build tools into venv/, packs the app with PyInstaller, adds a
private copy of PostgreSQL (from PG_HOME or the newest one installed), then runs
Inno Setup to make one setup file you can copy to another computer. Needs the
project set up first (setup.cmd) and Inno Setup 6 (winget install JRSoftware.InnoSetup).
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = HERE / "build"
DIST = HERE / "dist"
OUTPUT = HERE / "output"
PG_EXES = ["postgres", "initdb", "pg_ctl", "pg_dump", "pg_restore", "psql"]
VC_RUNTIME = ["vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"]


def step(msg):
    print(f"\n==> {msg}", flush=True)


def die(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def version() -> str:
    count = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return f"1.0.{count or 0}"


def find_postgres() -> Path:
    if os.getenv("PG_HOME"):
        home = Path(os.environ["PG_HOME"])
    else:
        found = sorted(glob.glob(r"C:\Program Files\PostgreSQL\*"), key=lambda p: int(Path(p).name) if Path(p).name.isdigit() else 0)
        if not found:
            die("PostgreSQL not found. Install PostgreSQL 16 or set PG_HOME to its folder.")
        home = Path(found[-1])
    for exe in PG_EXES:
        if not (home / "bin" / f"{exe}.exe").exists():
            die(f"{home} doesn't look like a PostgreSQL install (no bin\\{exe}.exe).")
    return home


def make_icon():
    from PIL import Image, ImageDraw, ImageFont
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, size - 8, size - 8), radius=56, fill=(79, 70, 229, 255))
    try:
        font = ImageFont.truetype("segoeuib.ttf", 120)
    except OSError:
        font = ImageFont.load_default()
    d.text((size / 2, size / 2 + 4), "RE", font=font, fill="white", anchor="mm")
    img.save(BUILD / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def bundle_postgres(app_dir: Path):
    home = find_postgres()
    target = app_dir / "pgsql"
    if target.exists():
        shutil.rmtree(target)
    (target / "bin").mkdir(parents=True)
    for exe in PG_EXES:
        shutil.copy2(home / "bin" / f"{exe}.exe", target / "bin")
    for dll in (home / "bin").glob("*.dll"):
        shutil.copy2(dll, target / "bin")
    # The C++ runtime PostgreSQL was built with (Microsoft allows shipping these next to the program).
    for dll in VC_RUNTIME:
        src = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / dll
        if src.exists() and not (target / "bin" / dll).exists():
            shutil.copy2(src, target / "bin")
    shutil.copytree(home / "lib", target / "lib", ignore=shutil.ignore_patterns("*.lib", "*.a", "pkgconfig"))
    shutil.copytree(home / "share", target / "share", ignore=shutil.ignore_patterns("doc", "*.sample"))
    for sample in ("postgresql.conf.sample", "pg_hba.conf.sample", "pg_ident.conf.sample", "pg_service.conf.sample", "psqlrc.sample"):
        if (home / "share" / sample).exists():
            shutil.copy2(home / "share" / sample, target / "share")  # initdb needs these
    if (home / "server_license.txt").exists():
        shutil.copy2(home / "server_license.txt", target / "LICENSE-PostgreSQL.txt")
    print(f"  PostgreSQL from {home}")


def find_iscc() -> str | None:
    for c in [shutil.which("iscc"), os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
              r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe"]:
        if c and Path(c).exists():
            return c
    return None


def main():
    if os.name != "nt":
        die("The installer is built on Windows (it bundles Windows PostgreSQL and makes a Windows setup.exe).")
    if not (ROOT / "venv" / "Scripts" / "python.exe").exists():
        die("venv\\ not found. Run setup.cmd first.")
    BUILD.mkdir(exist_ok=True)
    OUTPUT.mkdir(exist_ok=True)
    ver = version()

    step("Build tools")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(HERE / "requirements.txt")], check=True)

    step(f"Packing the app (version {ver})")
    make_icon()
    env = {**os.environ, "REPOEVAL_BUILD_DIR": str(BUILD)}
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--distpath", str(DIST), "--workpath", str(BUILD / "work"), str(HERE / "repo_eval.spec")],
                   cwd=ROOT, env=env, check=True)
    app_dir = DIST / "RepoEval"

    step("Adding PostgreSQL")
    bundle_postgres(app_dir)
    size = sum(f.stat().st_size for f in app_dir.rglob("*") if f.is_file()) / 1_048_576
    print(f"  app folder: {app_dir} ({size:.0f} MB)")

    step("Making the setup file")
    iscc = find_iscc()
    if not iscc:
        die("Inno Setup 6 is not installed, so only the app folder was built.\n"
            "Install it (winget install JRSoftware.InnoSetup) and run this again.")
    subprocess.run([iscc, "/Q", f"/DAppVersion={ver}", f"/DSourceDir={app_dir}", f"/DOutputDir={OUTPUT}", f"/DIconFile={BUILD / 'icon.ico'}",
                    str(HERE / "RepoEval.iss")], check=True)
    setup = OUTPUT / f"RepoEval-Setup-{ver}.exe"
    print(f"\nDone: {setup} ({setup.stat().st_size / 1_048_576:.0f} MB)")
    print("Copy that one file to another Windows 10/11 computer and run it.")


if __name__ == "__main__":
    main()
