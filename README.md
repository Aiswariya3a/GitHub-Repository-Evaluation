# GitHub Repository Evaluation

A Flask web app for evaluating student GitHub repositories against a rubric.
Instructors create evaluation sessions, add repositories, and run a multi-agent
evaluation pipeline backed by a local LLM (Ollama). Results, plagiarism matches
and human review decisions are stored in PostgreSQL, and PDF reports are
generated on demand.

## Quick start

Clone the repo, then run the setup for your OS. It installs whatever is
missing (asking first), sets everything up, and runs the tests.

| | Set up (once) | Start the app |
| --- | --- | --- |
| **Windows** | `setup.cmd` (double-click, or run in cmd/PowerShell) | `run.cmd` |
| **macOS / Linux** | `./setup.sh` | `./run.sh` |
| **Windows, Git Bash** | `./setup.sh` | `./run.sh` |

Then open http://localhost:5001 and sign in with the admin email and password
printed at the end of setup (also stored in `.env`).

```bash
git clone https://github.com/Aiswariya3a/GitHub-Repository-Evaluation.git
cd GitHub-Repository-Evaluation
./setup.sh            # Windows: setup.cmd
```

Both launchers find (or install) Python 3.11+ and run `scripts/bootstrap.py`,
which does the same steps on every OS and is safe to re-run:

1. checks for git, installing it if needed
2. creates `venv/` and installs `requirements.txt`. A `venv/` copied from
   another machine is detected and rebuilt.
3. creates `.env` from `example.env` and fills in what's missing: a
   `FLASK_SECRET_KEY`, the first admin login (`ADMIN_EMAIL`, plus a generated
   `ADMIN_PASSWORD`), and `$GITHUB_TOKEN` if set. Existing values are kept.
4. connects to PostgreSQL, offering to install PostgreSQL 16 natively if none
   is running, then creates the database and applies the schema
5. builds the app once to check it starts and that the admin account exists
6. installs/starts Ollama and pulls the models named in `.env`
7. runs the unit tests

System packages are installed with the OS package manager: winget (Windows),
Homebrew (macOS), or apt / dnf / pacman (Linux). Nothing requires Docker.

| Option | Effect |
| --- | --- |
| `-y`, `--yes` | install missing tools without prompting |
| `--no-models` | skip the Ollama model download (a few GB) |
| `--no-tests` | skip the unit tests |
| `--e2e` | also install Playwright + Chromium for `e2e/` |

### Everyday tasks

`manage.sh` (macOS, Linux, Git Bash) and `manage.cmd` (Windows) run the same
commands everywhere:

| Command | What it does |
| --- | --- |
| `./manage.sh doctor` | checks `.env`, the Python packages, PostgreSQL, `pg_dump`, Ollama and its models, and the port. Double-clicking `manage.cmd` runs this. |
| `./manage.sh backup` | saves the database and `snapshots/` + `evaluations/` to `backups/repo-eval-<date>.tar.gz` |
| `./manage.sh restore FILE` | loads a backup into this machine's database (asks you to type the database name first) |
| `./manage.sh test [--e2e]` | unit tests; `--e2e` also runs the browser tests against a running app |

A backup contains student data, so keep it private. It never includes `.env`,
and it leaves out `repos/` (clones), which the app downloads again when needed.
`backups/` is ignored by git.

### Moving to another machine

```bash
./manage.sh backup                      # old machine
git clone … && ./setup.sh               # new machine (Windows: setup.cmd)
./manage.sh restore repo-eval-<date>.tar.gz
./run.sh
```

Don't copy `venv/`; the setup rebuilds it. The new machine gets its own `.env`
and admin login. To keep the same secret key (so people stay signed in), copy
`FLASK_SECRET_KEY` across by hand. `pg_dump` must be at least as new as the
old machine's PostgreSQL; `doctor` shows which one it found.

### Desktop installer (Windows)

To give the app to someone as a program they install, build a setup file:

```bat
installer\build.cmd
```

It packs the app with PyInstaller, bundles PostgreSQL 16 from this machine and
writes `installer\output\RepoEval-Setup-<version>.exe` (about 50 MB) with
[Inno Setup](https://jrsoftware.org/isinfo.php). Set the project up first
(`setup.cmd`) and install Inno Setup 6 once with
`winget install JRSoftware.InnoSetup`. Copy that one file to another Windows 10/11 computer
and run it:

- it installs for the current user, so no administrator password is needed,
  and offers to install Git and Ollama with winget if they're missing
- each installed copy has its own database in `%LOCALAPPDATA%\RepoEval`,
  created on first run with a random password; nothing is shared between
  computers
- the app opens in its own window, already signed in as its owner
- the first start downloads the AI models (a few GB), with progress shown in
  the window title

The installer code lives in `installer/` and doesn't change the app itself. See
[installer/README.md](installer/README.md) for details.

## Documents in submissions

Besides code, ingestion collects the documents students submit: README files,
Markdown and text, PDF reports, Word (`.docx`), PowerPoint (`.pptx`),
spreadsheets and images. Their text is read and given to the AI for criteria
that are about documents:

- the built-in README and documentation criteria
- any criterion whose name or "What should the AI check?" description
  mentions a README, report, PDF, Word file, slides, screenshots, diagrams and
  so on, for example "A PDF report in docs/ explaining the design"

A document the criterion names is shown to the AI first. Images are listed by
name, folder and size only, because the local models can't see pictures. Files
identical to the session's starter code are labelled as not the student's work.
Configuration files such as `requirements.txt` aren't treated as documents.

Repositories evaluated before this was added keep their marks until they are
evaluated again.

## Requirements

Installed by the setup when missing:

- Python 3.11+
- git
- PostgreSQL 14+
- [Ollama](https://ollama.com) with `qwen2.5-coder:3b` and `phi4-mini:3.8b`
  (configurable in `.env`)
- Node.js, only for the Playwright e2e tests (not installed automatically)

## Configuration

All settings live in `.env` (see `example.env`):

| Variable | Purpose |
| --- | --- |
| `HOST`, `PORT` | where the web server listens (default `0.0.0.0:5001`) |
| `FLASK_SECRET_KEY` | signs login cookies; generated by the setup |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | first admin account, created on start while no users exist (password: 8+ chars, upper, lower, digit) |
| `DATA_DIR` | where clones, snapshots and evaluation output go (default: project folder; a relative path such as `data` is relative to the project) |
| `GITHUB_TOKEN` | GitHub API token; without it the API allows 60 requests/hour |
| `DATABASE_URL` | PostgreSQL connection URL |
| `OLLAMA_HOST`, `OLLAMA_PORT` | Ollama server address |
| `OLLAMA_TIMEOUT` | per-request inference timeout in seconds |
| `OLLAMA_CODE_MODEL`, `OLLAMA_REASONING_MODEL` | models used by the agents |

Tables and migrations (`database/schema.sql`, `database/migration_*.sql`) are
applied automatically on app start.

## Tests

```bash
pytest -m "not integration"     # unit tests, no external services needed
pytest -m integration           # needs Ollama + PostgreSQL
cd e2e && npm test              # Playwright, with the app running on :5001
```

The e2e tests change review state, so point them at a copy of your database. `E2E_BASE_URL` picks another server, and `E2E_CHANNEL=chrome` (or `msedge`) runs them on an installed browser instead of a downloaded Chromium.

## Project layout

```
app.py              Flask app factory (served by uvicorn; HOST/PORT from .env)
controllers/        HTTP blueprints
services/           business logic, GitHub access, ingestion, evaluation agents
repositories/       PostgreSQL queries
models/             domain types
database/           connection helper, schema and migrations
templates/, static/ UI
pdf_gen.py          PDF report generation
config/             language/extension map used during ingestion
scripts/            bootstrap.py (setup), manage.py (doctor/backup/restore/test), SQLite migration
setup.*, run.*,     launchers: .sh for macOS/Linux/Git Bash, .cmd for Windows
manage.*
installer/          Windows desktop installer (launcher, PyInstaller spec, Inno Setup script)
docs/               reference material (course rubric)
tests/, e2e/        unit and browser tests
```

Runtime folders, created under `DATA_DIR` and ignored by git: `repos/`
(clones), `snapshots/` (ingestion snapshots), `evaluations/` (per-step
pipeline output). PDF reports are built in a temporary folder and streamed to
the browser.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the request and evaluation flow.
