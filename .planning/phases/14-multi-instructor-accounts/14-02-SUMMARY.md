---
phase: 14-multi-instructor-accounts
plan: 02
subsystem: auth
tags: flask-login, auth, user-repository, password, bootstrap-admin
requires:
  - phase: 14-01-auth-schema
    provides: users, roles, session_shares tables; migration_004_auth.sql
provides:
  - UserRepository with 12 CRUD methods (parameterized queries)
  - AuthService with Flask-Login integration, User model (UserMixin)
  - Bootstrap admin from ADMIN_EMAIL/ADMIN_PASSWORD env vars
  - Backfill of existing HITL records with admin's UUID on first startup
  - AuthController with 5 endpoints (login page, login API, logout, me, change-password)
  - FLASK_SECRET_KEY env var replacing hardcoded secret (D-12)
  - ServiceContainer.auth field wired into app lifecycle
  - Password complexity enforcement (8+ chars, mixed case, digit)
affects: plans 14-03 and 14-04 (RBAC gates, admin UI, login template)
tech-stack:
  added:
    - flask-login (v0.6.3) — user session management
  patterns: Flask-Login UserMixin, LoginManager user_loader, blueprint controller pattern, ServiceContainer DI
key-files:
  created:
    - repositories/user_repository.py
    - services/auth_service.py
    - controllers/auth_controller.py
    - templates/login.html
  modified:
    - repositories/__init__.py
    - controllers/__init__.py
    - services/container.py
    - app.py
key-decisions:
  - "LoginManager.user_loader returns None for inactive users — prevents login on disabled accounts (D-03)"
  - "Generic error message 'Invalid email or password' on failed login — prevents email enumeration (T-14-04)"
  - "No remember-me cookie — browser sessions expire on close (D-11)"
  - "AuthService.init_app() called after blueprint registration in create_app() — ensures services are available"
  - "login.html stubbed with inline JS for form submission — full UI implementation in Plan 14-04"
  - "Backfill of existing HITL records happens during bootstrap_admin() on first startup — deferred from Plan 14-01"
requirements-completed: [AUTH-01, AUTH-02, AUTH-03, AUTH-05]
duration: 14min
completed: 2026-07-28
---

# Phase 14 Plan 02: Auth Backend Summary

**Complete auth backend: UserRepository, AuthService with Flask-Login protocol, AuthController (login/logout), wiring into ServiceContainer and app.py, FLASK_SECRET_KEY env var, and bootstrap admin from env vars.**

## Performance

- **Duration:** 14 min
- **Started:** 2026-07-28T13:29:00Z
- **Completed:** 2026-07-28T13:43:00Z
- **Tasks:** 3 (all auto)
- **Files created:** 4
- **Files modified:** 4
- **Commits:** 4 (3 tasks + 1 fix)

## Accomplishments

- **UserRepository** with 12 methods following existing psycopg/connect() pattern — all parameterized queries
- **AuthService** with Flask-Login LoginManager integration, User class (UserMixin), bootstrap admin account creation from env vars, password management, and backfill of legacy HITL records
- **AuthController** with 5 endpoints: GET /login, POST /api/auth/login (generic error — T-14-04), POST /api/auth/logout (@login_required), GET /api/auth/me (@login_required), POST /api/auth/change-password (@login_required)
- **FLASK_SECRET_KEY** env var with dev fallback (os.urandom(24).hex()) — resolves D-12 security finding
- **ServiceContainer** wired with `auth: AuthService` field, initialized in `create_app()`
- **Password complexity** enforced: 8+ chars, requires uppercase + lowercase + digit
- **Minimal login.html stub** so GET /login renders without error (full UI in Plan 14-04)

## Task Commits

Each task was committed atomically:

| # | Task | Type | Commit | Files |
|---|------|------|--------|-------|
| 1 | Create UserRepository + export | feat | `44d2786` | `repositories/user_repository.py`, `repositories/__init__.py` |
| 2 | Create AuthService | feat | `1202da7` | `services/auth_service.py` |
| 3 | Create AuthController + wiring | feat | `1742357` | `controllers/auth_controller.py`, `controllers/__init__.py`, `services/container.py`, `app.py`, `templates/login.html` |
| — | Fix route prefix | fix | `aec7078` | `controllers/auth_controller.py` |

## Files Created

- **`repositories/user_repository.py`** — 12 CRUD methods: create, get_by_email, get_by_id, get_by_id_with_role, set_password, clear_password_change_flag, set_active, list_users, count_users, backfill_session_ownership, backfill_hitl_performed_by, get_role_by_name
- **`services/auth_service.py`** — `User` class (UserMixin), `AuthService` class with init_app, bootstrap_admin, authenticate, change_password, admin_reset_password, admin_set_active, list_users, user_loader, _validate_password_complexity
- **`controllers/auth_controller.py`** — 5 endpoints on blueprint "auth": login_page, login_api, logout_api, me_api, change_password_api
- **`templates/login.html`** — Minimal login page stub with inline JS form submission (full UI in Plan 14-04)

## Files Modified

- **`repositories/__init__.py`** — Added `UserRepository` import and export
- **`controllers/__init__.py`** — Added `AuthController`, `auth_controller` imports and exports
- **`services/container.py`** — Added `AuthService` import, `auth` field to ServiceContainer dataclass, instantiation in `build()`
- **`app.py`** — Replaced hardcoded `secret_key` with `os.getenv("FLASK_SECRET_KEY", os.urandom(24).hex())`, added `AuthController` import and blueprint registration, added `auth.init_app(app)` call

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Missing dependency] Flask-Login not installed**
- **Found during:** Task 2
- **Issue:** `import flask_login` failed with ModuleNotFoundError
- **Fix:** Installed `flask-login` via pip
- **Files modified:** None (dependency install)
- **Commit:** Precedes commit `1202da7`

**2. [Rule 2 - Missing critical functionality] No login template for GET /login**
- **Found during:** Task 3
- **Issue:** `render_template("login.html")` would crash with TemplateNotFound since no login template exists yet
- **Fix:** Created a minimal `templates/login.html` stub with inline JS for form submission — styled to match existing dark theme via CSS variables
- **Files modified:** `templates/login.html` (created)
- **Commit:** `1742357`

**3. [Rule 1 - Bug] Blueprint url_prefix causing double-prefixed routes**
- **Found during:** Task 3 verification
- **Issue:** Blueprint defined with `url_prefix="/auth"` which combined with route paths like `/api/auth/login` producing `/auth/api/auth/login` instead of `/api/auth/login`
- **Fix:** Removed `url_prefix="/auth"` from Blueprint definition — routes already include full paths
- **Files modified:** `controllers/auth_controller.py`
- **Commit:** `aec7078`

## Threat Surface Scan

| Flag | File | Description |
|------|------|-------------|
| threat_flag: auth_endpoint | controllers/auth_controller.py | POST /api/auth/login — public endpoint with generic error message (T-14-04 mitigated) |
| threat_flag: auth_endpoint | controllers/auth_controller.py | POST /api/auth/logout — @login_required protected |
| threat_flag: auth_endpoint | controllers/auth_controller.py | GET /api/auth/me — @login_required protected, returns current_user profile |
| threat_flag: env_secret | app.py | FLASK_SECRET_KEY env var with dev fallback (T-14-06 mitigated) |
| threat_flag: startup | services/auth_service.py | bootstrap_admin creates admin account from env vars on first startup only |

All threat flags are intentional and consistent with the plan's `<threat_model>` — no unmitigated surface introduced.

## Known Stubs

| Stub | File | Line | Reason |
|------|------|------|--------|
| login.html minimal UI | templates/login.html | 1 | Full login page styling deferred to Plan 14-04 (admin UI / login page) |

## Self-Check: PASSED

- ✓ UserRepository has 12 methods, all with parameterized queries
- ✓ AuthService has authenticate, bootstrap_admin, change_password, admin_reset_password, admin_set_active
- ✓ Password complexity validator rejects weak passwords (8+ chars, mixed case, digit)
- ✓ AuthController has 5 endpoints (login_page, login_api, logout_api, me_api, change_password_api)
- ✓ app.py uses FLASK_SECRET_KEY env var (not hardcoded)
- ✓ AuthController blueprint registered in create_app()
- ✓ AuthService.init_app() called during app creation
- ✓ ServiceContainer has auth: AuthService field
- ✓ Routes verified: /login, /api/auth/login, /api/auth/logout, /api/auth/me, /api/auth/change-password

---

*Phase: 14-multi-instructor-accounts*
*Completed: 2026-07-28*
