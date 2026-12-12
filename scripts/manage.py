"""Day-to-day tasks that work the same on Windows, macOS and Linux.

Run through ./manage.sh (macOS, Linux, Git Bash) or manage.cmd (Windows):

    manage doctor                 check this machine is ready to run the app
    manage backup [--out FILE]    database + evaluation output -> one .tar.gz
    manage restore FILE [--yes]   load a backup here (replaces the database contents)
    manage test [--e2e]           unit tests; --e2e also runs the browser tests

A backup holds the PostgreSQL database (sessions, marks, reviews, users) and the
small output folders (snapshots/, evaluations/). It never holds .env, so secrets
stay on the machine they belong to. Cloned repositories are left out: the app
clones them again when it needs them.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OS = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")
DATA_FOLDERS = ("snapshots", "evaluations")
FORMAT = 1

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
COLOR = sys.stdout.isatty() and (OS != "windows" or os.getenv("WT_SESSION") or os.getenv("TERM"))
B, G, Y, R, N = ("\033[1m", "\033[32m", "\033[33m", "\033[31m", "\033[0m") if COLOR else ("",) * 5


def ok(msg): print(f"  {G}ok{N}    {msg}")
def warn(msg): print(f"  {Y}warn{N}  {msg}")
def bad(msg): print(f"  {R}fail{N}  {msg}")


def die(msg):
    print(f"{R}{msg}{N}", file=sys.stderr)
    sys.exit(1)


def load_env() -> dict[str, str]:
    try:
        from dotenv import dotenv_values
    except ImportError:
        die("The virtual environment is missing or incomplete. Run the setup first (setup.sh or setup.cmd).")
    values = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v is not None}
    for k, v in values.items():
        os.environ.setdefault(k, v)
    return values


def database_url(override: str | None = None) -> str:
    url = override or os.getenv("DATABASE_URL", "")
    if not url:
        die("DATABASE_URL is not set. Run the setup, or add it to .env.")
    return url


def with_db(url: str, name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path="/" + name))


def db_name(url: str) -> str:
    return urlsplit(url).path.lstrip("/") or "postgres"


def safe_url(url: str) -> str:
    """The URL with any password hidden, for messages."""
    parts = urlsplit(url)
    if parts.password:
        parts = parts._replace(netloc=parts.netloc.replace(":" + parts.password + "@", ":***@"))
    return urlunsplit(parts)


def data_dir() -> Path:
    from services.paths import data_dir as resolve
    return resolve()


# ------------------------------------------------------- PostgreSQL tools ---

def _version(tool: str) -> tuple[int, ...]:
    try:
        out = subprocess.run([tool, "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ()
    m = re.search(r"(\d+)(?:\.(\d+))?", out)
    return tuple(int(x) for x in m.groups() if x) if m else ()


def find_pg_tool(name: str) -> str:
    """pg_dump / pg_restore: from PATH, or the usual install folders, newest version first."""
    exe = name + (".exe" if OS == "windows" else "")
    candidates = [shutil.which(name)] if shutil.which(name) else []
    patterns = {
        "windows": [r"C:\Program Files\PostgreSQL\*\bin", r"C:\Program Files (x86)\PostgreSQL\*\bin"],
        "mac": ["/opt/homebrew/opt/postgresql@*/bin", "/opt/homebrew/opt/libpq/bin", "/usr/local/opt/postgresql@*/bin",
                "/usr/local/opt/libpq/bin", "/Applications/Postgres.app/Contents/Versions/*/bin"],
        "linux": ["/usr/lib/postgresql/*/bin", "/usr/pgsql-*/bin"],
    }[OS]
    for pattern in patterns:
        candidates += [str(Path(d) / exe) for d in glob.glob(pattern) if (Path(d) / exe).exists()]
    found = sorted({c for c in candidates if c}, key=_version, reverse=True)
    if not found:
        die(f"{name} was not found. It comes with PostgreSQL; run the setup, or install the PostgreSQL client tools.")
    return found[0]


def server_major(url: str) -> int | None:
    import psycopg
    try:
        with psycopg.connect(url, connect_timeout=5) as c:
            return int(c.execute("SHOW server_version_num").fetchone()[0]) // 10000
    except Exception:
        return None


# ---------------------------------------------------------------- doctor ---

def cmd_doctor(_args) -> int:
    print(f"{B}Checking this machine{N}  ({platform.system()} {platform.release()}, Python {platform.python_version()})")
    problems = 0
    env = load_env()
    if (ROOT / ".env").exists():
        ok(".env found")
    else:
        bad(".env is missing: run the setup"); problems += 1
    for key in ("FLASK_SECRET_KEY", "DATABASE_URL"):
        if not env.get(key):
            bad(f"{key} is empty in .env"); problems += 1

    missing = []
    for module in ("flask", "psycopg", "reportlab", "openpyxl", "flask_login"):
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    if missing:
        bad("Python packages missing: " + ", ".join(missing) + " (run the setup again)"); problems += 1
    else:
        ok("Python packages installed")

    url = env.get("DATABASE_URL", "")
    if url:
        import psycopg
        try:
            with psycopg.connect(url, connect_timeout=5) as c:
                version = c.execute("SHOW server_version").fetchone()[0]
                sessions = c.execute("SELECT to_regclass('evaluation_sessions') IS NOT NULL").fetchone()[0]
                count = c.execute("SELECT count(*) FROM evaluation_sessions").fetchone()[0] if sessions else 0
            ok(f"PostgreSQL {version.split()[0]} reachable at {safe_url(url)} ({count} sessions)")
        except Exception as exc:
            bad(f"Can't connect to {safe_url(url)}: {str(exc).splitlines()[0]}"); problems += 1

    for tool in ("pg_dump", "pg_restore"):
        try:
            path = find_pg_tool(tool)
            ok(f"{tool} found ({path})")
        except SystemExit:
            warn(f"{tool} not found: backup and restore won't work until the PostgreSQL client tools are installed")

    host = (env.get("OLLAMA_HOST") or "http://localhost").rstrip("/")
    port = env.get("OLLAMA_PORT") or "11434"
    try:
        with urllib.request.urlopen(f"{host}:{port}/api/tags", timeout=5) as r:
            have = {m["name"] for m in json.load(r).get("models", [])}
        ok(f"Ollama running at {host}:{port}")
        for key in ("OLLAMA_CODE_MODEL", "OLLAMA_REASONING_MODEL"):
            model = env.get(key)
            if model and model not in have and f"{model}:latest" not in have:
                warn(f"model {model} is not pulled yet: run  ollama pull {model}")
    except Exception:
        warn(f"Ollama is not reachable at {host}:{port}: the app opens, but evaluations can't run until Ollama is started")

    app_port = int(env.get("PORT") or 5001)
    with socket.socket() as s:
        busy = s.connect_ex(("127.0.0.1", app_port)) == 0
    (warn if busy else ok)(f"port {app_port} is " + ("already in use (the app may already be running, or set PORT in .env)" if busy else "free"))

    if not env.get("GITHUB_TOKEN"):
        warn("GITHUB_TOKEN is empty: public repositories work, but GitHub limits anonymous requests")
    print()
    print(f"{G}Ready.{N}" if not problems else f"{R}{problems} problem(s) to fix.{N}")
    return 1 if problems else 0


# ---------------------------------------------------------------- backup ---

def cmd_backup(args) -> int:
    load_env()
    url = database_url(args.database_url)
    pg_dump = find_pg_tool("pg_dump")
    major = server_major(url)
    if major is None:
        die(f"Can't connect to the database at {safe_url(url)}. Is PostgreSQL running?")
    tool_major = (_version(pg_dump) or (0,))[0]
    if tool_major and tool_major < major:
        die(f"{pg_dump} is version {tool_major} but the server is {major}; install PostgreSQL {major}+ client tools.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = Path(args.out) if args.out else ROOT / "backups" / f"repo-eval-{stamp}.tar.gz"
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "database.dump"
        print(f"Saving the database {db_name(url)} ...")
        result = subprocess.run([pg_dump, "--format=custom", "--no-owner", "--no-acl", f"--file={dump}", f"--dbname={url}"],
                                capture_output=True, text=True)
        if result.returncode:
            die("pg_dump failed: " + result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "pg_dump failed")
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        manifest = {"format": FORMAT, "created": datetime.now().isoformat(timespec="seconds"), "app_commit": commit,
                    "postgres_major": major, "database": db_name(url), "folders": []}
        base = data_dir()
        with tarfile.open(out, "w:gz") as tar:
            tar.add(dump, arcname="database.dump")
            for folder in DATA_FOLDERS:
                if (base / folder).is_dir():
                    tar.add(base / folder, arcname=f"data/{folder}")
                    manifest["folders"].append(folder)
            info = tarfile.TarInfo("manifest.json")
            raw = json.dumps(manifest, indent=2).encode()
            info.size = len(raw)
            import io
            tar.addfile(info, io.BytesIO(raw))
    size = out.stat().st_size / 1_048_576
    print(f"{G}Backup written:{N} {out}  ({size:.1f} MB)")
    print("It contains student data. Keep it somewhere private; .env (passwords, keys) is not included.")
    return 0


# --------------------------------------------------------------- restore ---

def _safe_members(tar: tarfile.TarFile):
    for m in tar.getmembers():
        target = Path(m.name)
        if target.is_absolute() or ".." in target.parts or m.issym() or m.islnk():
            die(f"Refusing to restore: the archive has an unsafe path ({m.name}).")
        yield m


def cmd_restore(args) -> int:
    load_env()
    url = database_url(args.database_url)
    archive = Path(args.file)
    if not archive.is_file():
        die(f"No such file: {archive}")
    with tarfile.open(archive, "r:gz") as tar:
        names = tar.getnames()
        if "database.dump" not in names or "manifest.json" not in names:
            die("This file is not a backup made by  manage backup.")
        manifest = json.load(tar.extractfile("manifest.json"))
    if manifest.get("format", 0) > FORMAT:
        die("This backup was made by a newer version of the app. Update the app first (git pull, then run the setup).")

    import psycopg
    admin = with_db(url, "postgres")
    name = db_name(url)
    try:
        with psycopg.connect(admin, autocommit=True, connect_timeout=5) as c:
            exists = c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
            sessions = 0
            if exists:
                with psycopg.connect(url, connect_timeout=5) as d:
                    if d.execute("SELECT to_regclass('evaluation_sessions') IS NOT NULL").fetchone()[0]:
                        sessions = d.execute("SELECT count(*) FROM evaluation_sessions").fetchone()[0]
    except Exception as exc:
        die(f"Can't connect to PostgreSQL at {safe_url(admin)}: {str(exc).splitlines()[0]}")

    print(f"Backup from {manifest.get('created')} (app {manifest.get('app_commit') or 'unknown'}), "
          f"folders: {', '.join(manifest.get('folders') or []) or 'none'}")
    print(f"Target database: {safe_url(url)}" + (f"  (it has {sessions} sessions now)" if exists else "  (will be created)"))
    if exists and not args.yes:
        reply = input(f"{Y}This replaces everything in {name} with the backup. Type the database name to continue: {N}").strip()
        if reply != name:
            die("Cancelled; nothing was changed.")

    if not exists:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute(f'CREATE DATABASE "{name}"')
    pg_restore = find_pg_tool("pg_restore")
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(archive, "r:gz") as tar:
            members = list(_safe_members(tar))
            if hasattr(tarfile, "data_filter"):  # Python 3.11.4+: also blocks device files and odd permissions
                tar.extractall(tmp, members=members, filter="data")
            else:
                tar.extractall(tmp, members=members)
        print("Loading the database ...")
        result = subprocess.run([pg_restore, "--clean", "--if-exists", "--no-owner", "--no-acl", "--single-transaction",
                                 f"--dbname={url}", str(Path(tmp) / "database.dump")], capture_output=True, text=True)
        if result.returncode:
            die("pg_restore failed; the database was left as it was.\n" + result.stderr.strip()[-1500:])
        base = data_dir()
        for folder in manifest.get("folders") or []:
            src = Path(tmp) / "data" / folder
            if src.is_dir():
                shutil.copytree(src, base / folder, dirs_exist_ok=True)
    print(f"{G}Restored.{N} Start the app (run.sh or run.cmd); it brings the tables up to date on start.")
    return 0


# ------------------------------------------------------------------ test ---

def cmd_test(args) -> int:
    code = subprocess.run([sys.executable, "-m", "pytest", "-m", "not integration", "-q", "-p", "no:cacheprovider"],
                          cwd=ROOT).returncode
    if not args.e2e or code:
        return code
    env = load_env()
    npx = shutil.which("npx")
    if not npx:
        die("npx was not found. Install Node.js 18+ and run the setup with --e2e.")
    missing = [k for k in ("E2E_EMAIL", "E2E_PASSWORD") if not os.getenv(k)]
    if missing:
        die("The browser tests sign in as a test user. Set " + " and ".join(missing) +
            " (an account on the app you are testing), start the app, then run again. "
            "Use a copy of the database: the tests create and delete sessions.")
    base = os.getenv("E2E_BASE_URL") or f"http://127.0.0.1:{env.get('PORT') or 5001}"
    print(f"Browser tests against {base}")
    return subprocess.run([npx, "playwright", "test", "--reporter=line"], cwd=ROOT / "e2e",
                          env={**os.environ, "E2E_BASE_URL": base}).returncode


def main() -> int:
    parser = argparse.ArgumentParser(prog="manage", description="Day-to-day tasks for GitHub Repository Evaluation.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="check this machine is ready to run the app")
    p = sub.add_parser("backup", help="save the database and evaluation output to one file")
    p.add_argument("--out", help="where to write the .tar.gz (default: backups/repo-eval-<date>.tar.gz)")
    p.add_argument("--database-url", help=argparse.SUPPRESS)
    p = sub.add_parser("restore", help="load a backup into this machine's database")
    p.add_argument("file")
    p.add_argument("-y", "--yes", action="store_true", help="don't ask before replacing the database contents")
    p.add_argument("--database-url", help="restore into this database instead of DATABASE_URL")
    p = sub.add_parser("test", help="run the tests")
    p.add_argument("--e2e", action="store_true", help="also run the browser tests (needs a running app)")
    args = parser.parse_args()
    return {"doctor": cmd_doctor, "backup": cmd_backup, "restore": cmd_restore, "test": cmd_test}[args.command](args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        die("Interrupted.")
