"""Desktop launcher: the app in its own window, with a private database on this computer.

What it does each time it opens:
  1. finds its home folder (Windows: %LOCALAPPDATA%\\RepoEval, macOS:
     ~/Library/Application Support/RepoEval, Linux: ~/.local/share/repo-eval;
     REPOEVAL_HOME overrides it)
  2. on first run, creates a PostgreSQL data folder there with a random password,
     a secret key and an owner account (settings.json in the same folder)
  3. starts that PostgreSQL on a free local port, then the app on another
  4. opens the window, signed in as the owner, and shuts both down when it closes

PostgreSQL comes from the `pgsql/` folder shipped next to the program; when
running from source it falls back to a PostgreSQL installed on the machine.
Nothing here listens on anything but 127.0.0.1.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import platform
import secrets
import shutil
import socket
import string
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

APP_NAME = "Repository Evaluation"
OS = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")
FROZEN = getattr(sys, "frozen", False)
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
INSTALL_DIR = Path(sys.executable).resolve().parent if FROZEN else BUNDLE
DB_NAME = "repo_eval"
NO_WINDOW = 0x08000000 if OS == "windows" else 0  # CREATE_NO_WINDOW: no console flashes

log = logging.getLogger("desktop")


# ------------------------------------------------------------------ places ---

def home_dir() -> Path:
    if os.getenv("REPOEVAL_HOME"):
        base = Path(os.environ["REPOEVAL_HOME"]).expanduser()
    elif OS == "windows":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "RepoEval"
    elif OS == "mac":
        base = Path.home() / "Library" / "Application Support" / "RepoEval"
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "repo-eval"
    base.mkdir(parents=True, exist_ok=True)
    return base


def pg_bin() -> Path:
    """Folder holding initdb/pg_ctl: the bundled copy first, then an installed PostgreSQL."""
    exe = "initdb" + (".exe" if OS == "windows" else "")
    bundled = [INSTALL_DIR / "pgsql" / "bin", BUNDLE / "pgsql" / "bin"]
    patterns = {
        "windows": [r"C:\Program Files\PostgreSQL\*\bin"],
        "mac": ["/opt/homebrew/opt/postgresql@*/bin", "/usr/local/opt/postgresql@*/bin",
                "/Applications/Postgres.app/Contents/Versions/*/bin"],
        "linux": ["/usr/lib/postgresql/*/bin", "/usr/pgsql-*/bin"],
    }[OS]
    installed = sorted((Path(p) for pat in patterns for p in glob.glob(pat)),
                       key=lambda p: [int(x) for x in "".join(c if c.isdigit() else " " for c in str(p)).split()] or [0],
                       reverse=True)
    on_path = [Path(shutil.which("initdb")).parent] if shutil.which("initdb") else []
    for folder in bundled + installed + on_path:
        if (folder / exe).exists():
            return folder
    raise RuntimeError("PostgreSQL was not found. Reinstall the app, or install PostgreSQL 14 or newer.")


def tool(name: str) -> str:
    return str(pg_bin() / (name + (".exe" if OS == "windows" else "")))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    log.info("run: %s", " ".join(Path(cmd[0]).name if i == 0 else c for i, c in enumerate(cmd)))
    result = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW, **kw)
    if result.returncode:
        raise RuntimeError(f"{Path(cmd[0]).name} failed:\n{(result.stderr or result.stdout).strip()[-1500:]}")
    return result


# ---------------------------------------------------------------- settings ---

def strong_password(n: int = 20) -> str:
    alphabet = string.ascii_letters + string.digits
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(n))
        if any(c.islower() for c in value) and any(c.isupper() for c in value) and any(c.isdigit() for c in value):
            return value


def load_settings(home: Path) -> dict:
    """settings.json in the home folder: made once, kept for good (secrets stay on this computer)."""
    path = home / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    defaults = {
        "db_password": strong_password(),
        "secret_key": secrets.token_hex(32),
        "owner_email": "owner@repo-eval.local",
        "owner_password": strong_password(),
        # Leave the models and Ollama address as the app's defaults unless changed here.
        "github_token": "",
    }
    changed = False
    for key, value in defaults.items():
        if key not in settings:
            settings[key], changed = value, True
    if changed:
        path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        if OS != "windows":
            path.chmod(0o600)
    return settings


# -------------------------------------------------------------- PostgreSQL ---

class Database:
    def __init__(self, home: Path, password: str):
        self.data = home / "pgdata"
        self.log_file = home / "logs" / "postgres.log"
        self.password = password
        self.port = 0

    def url(self, db: str = DB_NAME) -> str:
        return f"postgresql://postgres:{self.password}@127.0.0.1:{self.port}/{db}"

    def create_if_missing(self):
        if (self.data / "PG_VERSION").exists():
            return
        log.info("first run: creating the database folder")
        if self.data.exists():
            shutil.rmtree(self.data)  # a half-made folder from an interrupted first run
        pwfile = self.data.parent / "pw.tmp"
        pwfile.write_text(self.password, encoding="utf-8")
        try:
            run([tool("initdb"), "-D", str(self.data), "-U", "postgres", "--auth=scram-sha-256",
                 f"--pwfile={pwfile}", "-E", "UTF8", "--no-locale"])
        finally:
            pwfile.unlink(missing_ok=True)

    def start(self):
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        pg_ctl = tool("pg_ctl")
        # A previous run that crashed can leave the server up on an old port: stop it first.
        if subprocess.run([pg_ctl, "status", "-D", str(self.data)], capture_output=True,
                          creationflags=NO_WINDOW).returncode == 0:
            run([pg_ctl, "stop", "-D", str(self.data), "-m", "fast", "-w"])
        self.port = free_port()
        options = f"-p {self.port} -c listen_addresses=127.0.0.1"
        if OS != "windows":
            options += " -c unix_socket_directories=''"
        # Not run(): on Windows the server inherits pg_ctl's output pipes, so reading them would never end.
        out = self.log_file.parent / "pg_ctl.log"
        with open(out, "w", encoding="utf-8") as f:
            code = subprocess.run([pg_ctl, "start", "-D", str(self.data), "-l", str(self.log_file), "-w", "-t", "60",
                                   "-o", options], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                  creationflags=NO_WINDOW).returncode
        if code:
            raise RuntimeError("The database didn't start:\n" + out.read_text(encoding="utf-8", errors="replace")[-1500:]
                               + "\n" + self.log_file.read_text(encoding="utf-8", errors="replace")[-1500:])
        import psycopg
        with psycopg.connect(self.url("postgres"), autocommit=True) as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB_NAME,)).fetchone():
                c.execute(f'CREATE DATABASE "{DB_NAME}"')

    def stop(self):
        if self.port:
            subprocess.run([tool("pg_ctl"), "stop", "-D", str(self.data), "-m", "fast", "-w"],
                           capture_output=True, creationflags=NO_WINDOW)
            self.port = 0


# ------------------------------------------------------- helper programs ---

def make_git_findable():
    """The app downloads student repositories with git; GUI apps often miss it on PATH."""
    if shutil.which("git"):
        return True
    extra = {"windows": [r"C:\Program Files\Git\cmd", os.path.expandvars(r"%LOCALAPPDATA%\Programs\Git\cmd")],
             "mac": ["/opt/homebrew/bin", "/usr/local/bin"], "linux": ["/usr/local/bin"]}[OS]
    for folder in extra:
        if Path(folder, "git.exe" if OS == "windows" else "git").exists():
            os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
            return True
    return False


def start_ollama_if_installed():
    try:
        urllib.request.urlopen(ollama_url() + "/api/tags", timeout=2)
        return
    except Exception:
        pass
    candidates = [shutil.which("ollama"), os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"),
                  "/usr/local/bin/ollama", "/opt/homebrew/bin/ollama"]
    found = next((c for c in candidates if c and Path(c).exists()), None)
    if found:
        log.info("starting Ollama")
        subprocess.Popen([found, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=NO_WINDOW, start_new_session=OS != "windows")


def ollama_url() -> str:
    return os.getenv("OLLAMA_HOST", "http://localhost").rstrip("/") + ":" + os.getenv("OLLAMA_PORT", "11434")


def fetch_models(set_title):
    """Download the two AI models the first time (a few GB), showing progress in the title bar."""
    wanted = [os.getenv("OLLAMA_CODE_MODEL", "qwen2.5-coder:3b"), os.getenv("OLLAMA_REASONING_MODEL", "phi4-mini:3.8b")]
    for _ in range(60):  # Ollama may still be starting
        try:
            with urllib.request.urlopen(ollama_url() + "/api/tags", timeout=3) as r:
                have = {m["name"] for m in json.load(r).get("models", [])}
            break
        except Exception:
            time.sleep(2)
    else:
        log.warning("Ollama is not running: evaluations need it (install it from https://ollama.com)")
        set_title(f"{APP_NAME} — Ollama is not running, so evaluations can't start")
        return
    missing = [m for m in wanted if m not in have and f"{m}:latest" not in have]
    for i, model in enumerate(missing, 1):
        log.info("downloading model %s", model)
        req = urllib.request.Request(ollama_url() + "/api/pull", data=json.dumps({"model": model}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                last = -1
                for line in r:
                    event = json.loads(line or b"{}")
                    if event.get("error"):
                        raise RuntimeError(event["error"])
                    if event.get("total"):
                        pct = int(100 * event.get("completed", 0) / event["total"])
                        if pct != last:
                            last = pct
                            set_title(f"{APP_NAME} — downloading AI model {i} of {len(missing)} ({pct}%)")
        except Exception as exc:
            log.warning("model %s download failed: %s", model, exc)
            set_title(f"{APP_NAME} — AI model download failed; it will retry next time the app opens")
            return
    set_title(APP_NAME)


# --------------------------------------------------------------- the app ---

def add_desktop_sign_in(flask_app, token: str, owner_email: str):
    """Add /desktop/start to the app from outside, so the app's own code stays unchanged.

    It signs the owner in when the window opens. It needs the random per-launch token
    (never shown or stored) and only answers requests from this computer.
    """
    import hmac
    from flask import abort, redirect, request
    from flask_login import login_user
    from controllers import common
    from services.auth_service import User

    def desktop_start():
        given = request.args.get("token", "")
        if not hmac.compare_digest(given.encode(), token.encode()) or request.remote_addr not in ("127.0.0.1", "::1"):
            abort(404)
        users = flask_app.extensions["services"].auth.repository
        row = users.get_by_email(owner_email.strip().lower())
        if row is None or not row.get("is_active", True):
            abort(404)
        login_user(User(users.get_by_id_with_role(row["id"])), remember=False)
        return redirect("/")

    flask_app.add_url_rule("/desktop/start", "desktop_start", desktop_start)
    common.PUBLIC_ENDPOINTS.add("desktop_start")


class AppServer:
    def __init__(self, token: str, owner_email: str):
        self.token, self.owner_email = token, owner_email
        self.port = free_port()
        self.server = None
        self.thread = None

    def start(self):
        import uvicorn
        sys.path.insert(0, str(BUNDLE))
        import app as web  # reads the environment set above, creates tables, makes the owner account
        add_desktop_sign_in(web.app.wsgi_application, self.token, self.owner_email)
        config = uvicorn.Config(web.app, host="127.0.0.1", port=self.port, log_level="warning", lifespan="off")
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/login", timeout=2)
                return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("The app did not start within a minute.")

    def stop(self):
        if self.server:
            self.server.should_exit = True
            self.thread.join(timeout=10)


LOADING = """<!doctype html><html><body style="margin:0;height:100vh;display:grid;place-items:center;
background:#0b1020;color:#e5e7eb;font:16px system-ui,sans-serif"><div style="text-align:center">
<div style="font-size:22px;font-weight:600;margin-bottom:8px">Repository Evaluation</div>
<div id="m" style="opacity:.75">Starting…</div></div></body></html>"""


def error_page(message: str, home: Path) -> str:
    import html
    return f"""<!doctype html><html><body style="margin:0;padding:48px;background:#0b1020;color:#e5e7eb;
font:16px/1.5 system-ui,sans-serif"><h1 style="font-size:22px">The app couldn't start</h1>
<pre style="white-space:pre-wrap;background:#111833;padding:16px;border-radius:8px">{html.escape(message)}</pre>
<p>Details are in <code>{html.escape(str(home / 'logs'))}</code>. Close this window and open the app again;
if it keeps happening, send those log files to whoever set the app up.</p></body></html>"""


def main():
    home = home_dir()
    # The app loads .env from the working folder: make that this computer's home folder, so a
    # .env there can change settings (e.g. OLLAMA_REASONING_MODEL) and no other .env is picked up.
    os.chdir(home)
    (home / "logs").mkdir(exist_ok=True)
    logging.basicConfig(filename=home / "logs" / "app.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log.info("starting %s (frozen=%s, home=%s)", APP_NAME, FROZEN, home)
    settings = load_settings(home)
    db = Database(home, settings["db_password"])
    token = secrets.token_urlsafe(32)
    server = AppServer(token, settings["owner_email"])

    import webview
    window = webview.create_window(APP_NAME, html=LOADING, width=1360, height=900, min_size=(900, 640))

    def boot():
        try:
            def say(text):
                window.evaluate_js(f"document.getElementById('m').textContent={json.dumps(text)}")
            say("Starting the database…")
            db.create_if_missing()
            db.start()
            os.environ.update({
                "DATABASE_URL": db.url(),
                "FLASK_SECRET_KEY": settings["secret_key"],
                "ADMIN_EMAIL": settings["owner_email"],
                "ADMIN_PASSWORD": settings["owner_password"],
                "DATA_DIR": str(home / "data"),
            })
            if settings.get("github_token"):
                os.environ["GITHUB_TOKEN"] = settings["github_token"]
            if not make_git_findable():
                log.warning("git not found: repositories can't be downloaded until Git is installed")
            start_ollama_if_installed()
            say("Opening the app…")
            server.start()
            log.info("app listening on 127.0.0.1:%s (database on %s)", server.port, db.port)
            threading.Thread(target=fetch_models, args=(window.set_title,), daemon=True).start()
            window.load_url(f"http://127.0.0.1:{server.port}/desktop/start?token={token}")
        except Exception as exc:
            log.exception("start-up failed")
            window.load_html(error_page(str(exc), home))

    def signed_out():
        # Signing out of a one-person desktop app just signs the owner back in.
        url = window.get_current_url() or ""
        if server.port and url.startswith(f"http://127.0.0.1:{server.port}/login"):
            window.load_url(f"http://127.0.0.1:{server.port}/desktop/start?token={token}")

    window.events.loaded += signed_out
    try:
        webview.start(boot, private_mode=False, storage_path=str(home / "webview"))
    finally:
        log.info("closing")
        server.stop()
        db.stop()


if __name__ == "__main__":
    main()
