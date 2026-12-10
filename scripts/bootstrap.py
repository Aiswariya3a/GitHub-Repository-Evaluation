"""Cross-platform local setup for GitHub Repository Evaluation.

Run through ./setup.sh (Linux/macOS) or setup.cmd (Windows), or directly:

    python scripts/bootstrap.py [--yes] [--no-models] [--no-tests] [--e2e]

Uses only the standard library until the virtualenv exists, so it works with
any Python 3.11+. Every step checks what is already in place, so re-running is
safe. System packages (git, PostgreSQL, Ollama) are installed with the OS
package manager (apt, dnf, pacman, Homebrew or winget) after confirmation.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import secrets
import shutil
import string
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

MIN_PYTHON = (3, 11)
ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / "venv"
ENV_FILE = ROOT / ".env"
OS = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

COLOR = sys.stdout.isatty() and (OS != "windows" or os.getenv("WT_SESSION") or os.getenv("TERM"))
B, G, Y, R, N = ("\033[1m", "\033[32m", "\033[33m", "\033[31m", "\033[0m") if COLOR else ("",) * 5
ARGS: argparse.Namespace
GENERATED: dict[str, str] = {}
LOGIN: dict[str, str] = {}


# --------------------------------------------------------------- helpers ---
def step(msg): print(f"\n{B}==> {msg}{N}", flush=True)
def ok(msg): print(f"  {G}✓{N} {msg}", flush=True)
def warn(msg): print(f"  {Y}!{N} {msg}", flush=True)


def die(msg):
    print(f"\n{R}Error:{N} {msg}", file=sys.stderr)
    sys.exit(1)


def ask(prompt: str, default: str = "") -> str:
    """Prompt on a terminal; return the default when non-interactive or input ends."""
    if not sys.stdin or not sys.stdin.isatty():
        return default
    try:
        return input(f"  {prompt}").strip() or default
    except EOFError:
        print()
        return default


def confirm(question: str) -> bool:
    return ARGS.yes or ask(f"{question} [y/N] ", "n").lower().startswith("y")


def run(cmd, check=True, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, **kw)


def quiet(cmd) -> bool:
    try:
        return run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def package_manager() -> str | None:
    if OS == "windows":
        return "winget" if shutil.which("winget") else None
    if OS == "mac":
        return "brew" if shutil.which("brew") else None
    for pm in ("apt-get", "dnf", "pacman"):
        if shutil.which(pm):
            return pm
    return None


PM = package_manager()
SUDO = ["sudo"] if OS == "linux" and os.geteuid() != 0 and shutil.which("sudo") else []
# Runs a command as the "postgres" OS user (Linux package installs).
AS_POSTGRES = ["sudo", "-u", "postgres"] if shutil.which("sudo") else ["runuser", "-u", "postgres", "--"]


def pm_install(packages: dict[str, str | list[str]]) -> bool:
    """Install with the detected package manager. `packages` maps manager -> package(s)."""
    pkg = packages.get(PM or "")
    if not pkg:
        return False
    pkgs = pkg if isinstance(pkg, list) else [pkg]
    try:
        if PM == "apt-get":
            run(SUDO + ["apt-get", "update", "-qq"])
            run(SUDO + ["apt-get", "install", "-y", *pkgs])
        elif PM == "dnf":
            run(SUDO + ["dnf", "install", "-y", *pkgs])
        elif PM == "pacman":
            run(SUDO + ["pacman", "-S", "--noconfirm", "--needed", *pkgs])
        elif PM == "brew":
            run(["brew", "install", *pkgs])
        elif PM == "winget":
            for p in pkgs:
                run(["winget", "install", "-e", "--id", p, "--silent",
                     "--accept-package-agreements", "--accept-source-agreements"])
        return True
    except (subprocess.CalledProcessError, OSError) as exc:
        warn(f"install failed: {exc}")
        return False


def wait_for(check, seconds: int) -> bool:
    for _ in range(seconds):
        if check():
            return True
        time.sleep(1)
    return False


def read_env() -> dict[str, str]:
    values = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if OS == "windows" else "bin/python")


def vpy(code: str, *args: str, check=True) -> subprocess.CompletedProcess:
    """Run a snippet with the venv's Python (where psycopg etc. are installed)."""
    env = {**os.environ, "PYTHONUTF8": "1"}
    return run([str(venv_python()), "-c", code, *args], check=check, cwd=ROOT, env=env,
               capture_output=True, text=True)


# ----------------------------------------------------------------- steps ---
def check_git():
    step(f"System tools ({OS}, package manager: {PM or 'none'})")
    ok(f"Python {platform.python_version()} ({sys.executable})")
    if not shutil.which("git"):
        warn("git not found (needed to clone the repositories being evaluated)")
        if not (confirm("Install git?") and pm_install(
                {"apt-get": "git", "dnf": "git", "pacman": "git", "brew": "git", "winget": "Git.Git"})):
            die("git is required. Install it from https://git-scm.com and re-run.")
        if OS == "windows":
            os.environ["PATH"] += os.pathsep + r"C:\Program Files\Git\cmd"
    out = run(["git", "--version"], capture_output=True, text=True).stdout.strip()
    ok(out)


def setup_venv():
    step("Python virtual environment (venv/)")
    py = venv_python()
    if VENV.exists() and not quiet([str(py), "-c",
                                    f"import sys; sys.exit(sys.version_info < {MIN_PYTHON})"]):
        warn("existing venv/ is broken or from another machine; recreating it")
        shutil.rmtree(VENV, ignore_errors=True)
    if not VENV.exists():
        try:
            run([sys.executable, "-m", "venv", str(VENV)])
        except subprocess.CalledProcessError:
            die("Could not create a venv. On Debian/Ubuntu: sudo apt install python3-venv")
        ok("created venv/")
    run([str(py), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--upgrade", "pip"])
    run([str(py), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
         "-r", str(ROOT / "requirements.txt")])
    ok("dependencies installed from requirements.txt")


def generate_password(length: int = 16) -> str:
    """Random password that satisfies the app's rules (upper, lower, digit, 8+ chars)."""
    alphabet = string.ascii_letters + string.digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isupper() for c in pw) and any(c.islower() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def set_env_values(values: dict[str, str]):
    """Fill KEY= lines that are empty, or append the key; never touches keys that have a value."""
    text = ENV_FILE.read_text(encoding="utf-8")
    for key, value in values.items():
        pattern = re.compile(rf"^{re.escape(key)}[ \t]*=[ \t]*$", re.M)
        if pattern.search(text):
            text = pattern.sub(lambda _: f"{key}={value}", text, count=1)
        else:
            text = text.rstrip("\n") + f"\n{key}={value}\n"
    ENV_FILE.write_text(text, encoding="utf-8")


def setup_env_file():
    step("Configuration (.env)")
    if ENV_FILE.exists():
        ok("found .env (existing values are kept)")
    else:
        shutil.copyfile(ROOT / "example.env", ENV_FILE)
        ok("created .env from example.env")

    env, missing = read_env(), {}
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token and not env.get("GITHUB_TOKEN"):
        missing["GITHUB_TOKEN"] = token
    if not env.get("FLASK_SECRET_KEY"):
        missing["FLASK_SECRET_KEY"] = secrets.token_hex(32)

    # Every page needs a login; the first admin is created from these on app start.
    if not env.get("ADMIN_EMAIL"):
        email = os.getenv("ADMIN_EMAIL", "").strip()
        if not email and not ARGS.yes:
            email = ask("Admin email for the first login [admin@example.com]: ")
        missing["ADMIN_EMAIL"] = (email or "admin@example.com").lower()
    if not env.get("ADMIN_PASSWORD"):
        missing["ADMIN_PASSWORD"] = os.getenv("ADMIN_PASSWORD") or generate_password()
        GENERATED["admin_password"] = missing["ADMIN_PASSWORD"]

    if missing:
        set_env_values(missing)
        ok("added to .env: " + ", ".join(sorted(missing)))
    if not read_env().get("GITHUB_TOKEN"):
        warn("GITHUB_TOKEN is empty: public repos work, but GitHub allows only 60 API requests/hour")


# ------------------------------------------------------------ PostgreSQL ---
PG_PROBE = """
import sys, psycopg
from urllib.parse import urlsplit
admin = urlsplit(sys.argv[1])._replace(path="/postgres").geturl()
try:
    psycopg.connect(admin, connect_timeout=3).close()
except psycopg.OperationalError as e:
    m = str(e).lower()
    sys.exit(2 if ("password" in m or "authentication" in m or "role" in m) else 1)
"""

PG_CREATE_DB = """
import sys, psycopg
from psycopg import sql
from urllib.parse import urlsplit
url = urlsplit(sys.argv[1])
name = url.path.lstrip("/") or "postgres"
with psycopg.connect(url._replace(path="/postgres").geturl(), autocommit=True) as db:
    if db.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
        print(f"database '{name}' exists")
    else:
        db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        print(f"created database '{name}'")
"""


def pg_status(url: str) -> int:
    return vpy(PG_PROBE, url, check=False).returncode


def require(success: bool):
    if not success:
        raise RuntimeError("package install failed")


def install_postgres(url: str) -> bool:
    u = urlsplit(url)
    user, password, port = u.username or "postgres", u.password or "postgres", str(u.port or 5432)
    try:
        if PM == "apt-get":
            require(pm_install({"apt-get": "postgresql"}))
            quiet(SUDO + ["systemctl", "enable", "--now", "postgresql"]) or quiet(SUDO + ["service", "postgresql", "start"])
        elif PM == "dnf":
            require(pm_install({"dnf": ["postgresql-server", "postgresql"]}))
            quiet(SUDO + ["postgresql-setup", "--initdb"])
            run(SUDO + ["systemctl", "enable", "--now", "postgresql"])
        elif PM == "pacman":
            require(pm_install({"pacman": "postgresql"}))
            if not Path("/var/lib/postgres/data/base").exists():
                run(AS_POSTGRES + ["initdb", "-D", "/var/lib/postgres/data"])
            run(SUDO + ["systemctl", "enable", "--now", "postgresql"])
        elif PM == "brew":
            run(["brew", "install", "postgresql@16"])
            run(["brew", "services", "start", "postgresql@16"])
        elif PM == "winget":
            # EDB installer, unattended; superuser password and port taken from DATABASE_URL.
            run(["winget", "install", "-e", "--id", "PostgreSQL.PostgreSQL.16", "--silent",
                 "--accept-package-agreements", "--accept-source-agreements", "--override",
                 f"--mode unattended --unattendedmodeui none --superpassword {password} --serverport {port}"])
        else:
            return False
    except (subprocess.CalledProcessError, RuntimeError, OSError) as exc:
        warn(f"PostgreSQL install failed: {exc}")
        return False

    # Native Linux/macOS installs use peer auth and have no password for the role
    # (Homebrew has no "postgres" role at all): align it with DATABASE_URL.
    if PM in ("apt-get", "dnf", "pacman", "brew"):
        wait_for(lambda: pg_status(url) != 1, 30)   # 2 = up but password not set yet
        sql = (f"DO $$BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='{user}') "
               f"THEN CREATE ROLE \"{user}\" LOGIN SUPERUSER; END IF; END$$; "
               f"ALTER ROLE \"{user}\" WITH LOGIN PASSWORD '{password}';")
        if PM == "brew":
            prefix = run(["brew", "--prefix", "postgresql@16"], capture_output=True, text=True).stdout.strip()
            wait_for(lambda: quiet([f"{prefix}/bin/pg_isready", "-q"]), 30)
            quiet([f"{prefix}/bin/psql", "-d", "postgres", "-qc", sql])
        else:
            quiet(AS_POSTGRES + ["psql", "-qc", sql])
    return wait_for(lambda: pg_status(url) == 0, 60)


def setup_postgres():
    step("PostgreSQL")
    url = read_env().get("DATABASE_URL", "")
    if not url:
        die("DATABASE_URL is empty in .env")
    shown = url.replace(f":{urlsplit(url).password}@", ":***@") if urlsplit(url).password else url

    status = pg_status(url)
    if status == 2:
        die("A PostgreSQL server is running but rejected the user/password in DATABASE_URL. "
            "Fix DATABASE_URL in .env and re-run.")
    if status != 0:
        warn(f"no PostgreSQL server reachable at {shown}")
        if not (PM and confirm(f"Install PostgreSQL 16 with {PM}?") and install_postgres(url)):
            die("PostgreSQL is required. Install PostgreSQL 14+ (https://www.postgresql.org/download/), "
                "make DATABASE_URL in .env match its user/password, and re-run.")
        ok("PostgreSQL installed and running")
    else:
        ok(f"server reachable ({shown})")

    ok(vpy(PG_CREATE_DB, url).stdout.strip())
    res = vpy("from dotenv import load_dotenv; load_dotenv(); "
              "from database.postgres import initialize_database; initialize_database()", check=False)
    if res.returncode != 0:
        die(f"Applying the schema failed:\n{res.stderr}")
    ok("schema and migrations applied")


# ------------------------------------------------------------ app check ---
APP_CHECK = """
import os, sys, logging
logging.disable(logging.CRITICAL)
from dotenv import load_dotenv; load_dotenv()
import app  # builds the Flask app: services, schema, LoginManager, bootstrap admin
from database import connect
with connect() as db:
    users = db.execute("SELECT count(*) AS n FROM users").fetchone()["n"]
    admin = db.execute("SELECT 1 FROM users WHERE email = %s",
                       ((os.getenv("ADMIN_EMAIL") or "").strip().lower(),)).fetchone()
print(users, 1 if admin else 0)
"""


def check_app():
    step("Application check")
    res = vpy(APP_CHECK, check=False)
    if res.returncode != 0:
        die(f"The app failed to start:\n{res.stderr.strip()[-2000:]}")
    users, admin_exists = (int(x) for x in res.stdout.split()[-2:])
    ok(f"app builds and connects ({users} user account{'s' if users != 1 else ''})")
    env = read_env()
    if admin_exists:
        ok(f"admin login: {env.get('ADMIN_EMAIL')}")
        if GENERATED.get("admin_password"):
            LOGIN["email"], LOGIN["password"] = env["ADMIN_EMAIL"], GENERATED["admin_password"]
    elif users:
        ok("user accounts already exist; ADMIN_EMAIL/ADMIN_PASSWORD are only used for an empty database")
    else:
        warn("no user accounts: set a valid ADMIN_EMAIL and ADMIN_PASSWORD in .env "
             "(8+ chars, upper, lower, digit) and re-run")


# ---------------------------------------------------------------- Ollama ---
def find_ollama() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    candidates = {
        "windows": [Path(os.getenv("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"],
        "mac": [Path("/Applications/Ollama.app/Contents/Resources/ollama"), Path("/opt/homebrew/bin/ollama")],
        "linux": [Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")],
    }[OS]
    return next((str(p) for p in candidates if p.exists()), None)


def setup_ollama():
    step("Ollama (local LLM)")
    env = read_env()
    base = f"{env.get('OLLAMA_HOST') or 'http://localhost'}:{env.get('OLLAMA_PORT') or '11434'}"

    def up() -> bool:
        try:
            urllib.request.urlopen(f"{base}/api/tags", timeout=3).close()
            return True
        except OSError:
            return False

    ollama = find_ollama()
    if not ollama and not up():
        warn("Ollama not found")
        if confirm("Install Ollama?"):
            if OS == "linux":
                quiet(["sh", "-c", "curl -fsSL https://ollama.com/install.sh | sh"])
            else:
                pm_install({"brew": "ollama", "winget": "Ollama.Ollama"})
            ollama = find_ollama()

    if ollama and not up():
        flags = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} \
            if OS == "windows" else {"start_new_session": True}
        subprocess.Popen([ollama, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
        wait_for(up, 20)

    if not up():
        warn("Ollama is not running: the web app works, but evaluations will fail until it is "
             "installed and running (https://ollama.com/download)")
        return
    ok(f"Ollama server reachable at {base}")

    if ARGS.no_models:
        warn("skipped model download (--no-models)")
        return
    models = [env.get("OLLAMA_CODE_MODEL") or "qwen2.5-coder:3b",
              env.get("OLLAMA_REASONING_MODEL") or "phi4-mini:3.8b"]
    with urllib.request.urlopen(f"{base}/api/tags", timeout=5) as resp:
        have = {m["name"] for m in json.load(resp).get("models", [])}
    for model in models:
        if model in have or f"{model}:latest" in have:
            ok(f"model {model} present")
        elif not ollama:
            warn(f"model {model} missing; pull it with: ollama pull {model}")
        else:
            print(f"  pulling {model} ...", flush=True)
            if run([ollama, "pull", model], check=False).returncode == 0:
                ok(f"model {model} pulled")
            else:
                warn(f"could not pull {model}")


# ------------------------------------------------------------ extras ---
def setup_e2e():
    step("Playwright e2e tests")
    npm = shutil.which("npm")
    if not npm:
        die("Node.js/npm is required for --e2e (https://nodejs.org).")
    npx = shutil.which("npx")
    run([npm, "ci", "--silent"], cwd=ROOT / "e2e")
    run([npx, "playwright", "install", "chromium"], cwd=ROOT / "e2e")
    ok("Playwright + Chromium installed (with the app running: cd e2e && npm test)")


def run_tests() -> bool:
    step("Unit tests")
    return run([str(venv_python()), "-m", "pytest", "-m", "not integration", "-q", "-p", "no:cacheprovider"],
               cwd=ROOT, check=False).returncode == 0


def main():
    global ARGS
    parser = argparse.ArgumentParser(description="Set up GitHub Repository Evaluation on this machine.")
    parser.add_argument("-y", "--yes", action="store_true", help="install missing system tools without prompting")
    parser.add_argument("--no-models", action="store_true", help="skip pulling Ollama models (a few GB)")
    parser.add_argument("--no-tests", action="store_true", help="skip the unit tests")
    parser.add_argument("--e2e", action="store_true", help="also install Playwright + Chromium for e2e/")
    ARGS = parser.parse_args()

    if sys.version_info < MIN_PYTHON:
        die(f"Python {'.'.join(map(str, MIN_PYTHON))}+ is required (this is {platform.python_version()}).")

    check_git()
    setup_venv()
    setup_env_file()
    setup_postgres()
    check_app()
    setup_ollama()
    if ARGS.e2e:
        setup_e2e()
    tests_ok = True if ARGS.no_tests else run_tests()

    step("Setup complete" if tests_ok else "Setup complete, but some unit tests failed")
    launcher = "run.cmd" if OS == "windows" else "./run.sh"
    print(f"  Start the app:  {launcher}\n  Then open:      http://localhost:{read_env().get('PORT') or 5001}")
    if LOGIN:
        print(f"\n  {B}Sign in with{N}  {LOGIN['email']} / {LOGIN['password']}\n"
              "  (saved in .env as ADMIN_PASSWORD; change it after your first login)")
    sys.exit(0 if tests_ok else 1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        die("interrupted")
