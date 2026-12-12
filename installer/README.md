# Windows installer

Makes **one file, `RepoEval-Setup-<version>.exe`**, that you can copy to another
Windows 10/11 computer. Running it installs Repository Evaluation like any other
program: Start-menu icon, its own window, no browser, no Python, no setup steps.

## What the person installing it gets

- The app, opening in its own window and already signed in as the computer's owner.
- **A private database on that computer.** PostgreSQL ships inside the app and
  runs only while the app is open, only for that computer (127.0.0.1). Their
  sessions, marks and reviews stay on their machine.
- Git and Ollama installed for them when missing (ticked boxes in the setup,
  done with winget; Windows asks once for permission to install Git).
- The two AI models (about 5 GB) downloaded the first time the app opens. The
  window title shows the progress, and the app can be used meanwhile.
- No administrator password: it installs for the current user only.

Everything the app stores lives in `%LOCALAPPDATA%\RepoEval`:

| | |
| --- | --- |
| `pgdata\` | the database |
| `data\` | downloaded repositories and evaluation output |
| `logs\` | `app.log` and `postgres.log`, for when something goes wrong |
| `settings.json` | the database password, secret key and owner login, made on first run |
| `.env` (optional) | settings to change, e.g. `OLLAMA_REASONING_MODEL=phi4-mini:latest` or `GITHUB_TOKEN=…` |

Uninstalling removes the program and keeps that folder, so reinstalling keeps
the data. Delete the folder by hand to remove the data too. `manage backup`
from the source version can't read this database directly; to move data
between computers, copy the whole `RepoEval` folder while the app is closed.

## Building it (on your Windows machine)

1. Run `setup.cmd` once (the project needs its `venv` and a local PostgreSQL 16).
2. Install Inno Setup 6: `winget install JRSoftware.InnoSetup`
3. Run `installer\build.cmd`

The result is in `installer\output\`. The build takes about five minutes;
`installer\build\` and `installer\dist\` are working folders (ignored by git).
`dist\RepoEval\RepoEval.exe` also runs on its own, without installing.

| File | What it is |
| --- | --- |
| `launcher.py` | starts the database and the app, opens the window, signs the owner in |
| `repo_eval.spec` | what PyInstaller packs into the app |
| `RepoEval.iss` | the Inno Setup script for the setup file |
| `build.py`, `build.cmd` | runs the whole build |

The app's own code isn't changed for the desktop version: the launcher adds the
owner's sign-in from outside. Set `REPOEVAL_HOME` to run a copy against a
different folder (useful for testing).

## Before giving it to other people

- The setup file isn't signed, so Windows SmartScreen will warn "Windows protected
  your PC" (click **More info → Run anyway**). A code-signing certificate removes that.
- It's built for 64-bit Windows 10 and 11 only.
