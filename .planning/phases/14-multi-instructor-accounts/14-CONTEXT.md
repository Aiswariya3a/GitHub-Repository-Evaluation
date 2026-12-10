# Phase 14: Multi-Instructor Accounts & RBAC — Context

**Gathered:** 2026-07-28
**Status:** Ready for planning

<domain>
## Phase Boundary

Add user authentication (register/login/logout) via Flask-Login with two roles (admin/instructor), admin management of instructors, session ownership by user, and HITL identity integration. All 8 AUTH requirements from REQUIREMENTS.md are in scope. Self-service email infrastructure (SMTP) is out of scope.

</domain>

<decisions>
## Implementation Decisions

### Registration Model
- **D-01:** Admin-only invite — no open registration. Admin creates instructor accounts directly.
- **D-02:** Admin sets a temporary password; instructor must change it on first login.
- **D-03:** Disabled accounts use soft-disable (`is_active` flag). Data is preserved; admin can reassign sessions.
- **D-04:** User profile includes email, display name, department, and role (via roles table FK).
- **D-05:** Single admin account only — bootstrapped via `ADMIN_EMAIL`/`ADMIN_PASSWORD` env vars on first startup. Instructors cannot be promoted to admin.
- **D-06:** Admin management lives on the Settings page's Users tab (not a dedicated admin route).
- **D-07:** When admin disables an instructor, their sessions remain as-is (admin can reassign manually).

### Password & Security
- **D-08:** Password hashing uses Werkzeug's built-in `generate_password_hash` (pbkdf2:sha256) — no extra dependencies.
- **D-09:** Password complexity: minimum 8 characters, requires mixed case + digit.
- **D-10:** Password reset is admin-only (admin sets a new temp password on the Users tab). No self-service forgot-password flow.
- **D-11:** Sessions are browser-session-only (expire on close). No persistent remember-me.
- **D-12:** `app.secret_key` moved to `FLASK_SECRET_KEY` env var with a dev fallback (generated random hex). Fixes the hardcoded security issue flagged in CONCERNS.md.

### Role & Permission Model
- **D-13:** Roles stored in a `roles` table (extensible) rather than a simple boolean flag — future-proof for additional roles.
- **D-14:** Two roles: `admin` and `instructor`. Admin = instructor privileges + user management + full session visibility across all users.
- **D-15:** Permission checks use role-level guards (`current_user.role == 'admin'`), not granular per-action permissions.
- **D-16:** Route protection via `@login_required` decorator per route (not global before_request).

### Session Ownership Migration
- **D-17:** Existing sessions auto-assigned to the bootstrap admin during first startup (migration script).
- **D-18:** Sessions can be shared with other instructors via a `session_shares` join table (session_id, user_id, shared_by, created_at). Admin uses a Share button on session detail.
- **D-19:** Shared instructors get full collaborator access (same as owner — add repos, run evaluations, view results).

### HITL Identity Integration
- **D-20:** `audit_log.performed_by`, `score_overrides.overridden_by`, and `review_queue.assigned_reviewer` replaced with FK to `users.id`. Existing records backfilled with the bootstrap admin's ID.
- **D-21:** UI displays the user's display name for `performed_by`.
- **D-22:** Review API endpoints auto-inject `current_user.id` from the Flask session — no explicit user_id parameter required in controller code.

### Auth Routes & Navigation
- **D-23:** Auth routes: `/login` (GET/POST), `/logout` (POST), admin user management on Settings page's Users tab.
- **D-24:** User info (display name, role badge, logout) displayed in a top bar (not sidebar header).

### API Session Filtering
- **D-25:** Existing session endpoints filter by `created_by` user ID automatically — instructors see only their own sessions (plus shared sessions). Admin sees all.

### Database Schema
- **D-26:** New tables: `users` (email, password_hash, display_name, department, is_active, role_id, created_at, updated_at), `roles` (name, description), `session_shares` (session_id, user_id, shared_by, created_at).
- **D-27:** `evaluation_sessions` gets a `created_by` FK column referencing `users.id`.
- **D-28:** Users table uses minimal profile fields + roles FK (not extended with timestamps beyond created_at/updated_at).

### Admin User Management UI
- **D-29:** Users tab on Settings page shows a table of users with name, email, role, status, created_at. Inline invite form at top, disable/enable toggle per row.
- **D-30:** Login page is a branded card with app identity, email + password fields, and login button.

### OpenCode's Discretion
- Exact login page styling and layout details
- Session sharing UI component design (Share button placement, user picker pattern)
- Error message wording and flash message styling for auth flows
- Password change form design (first-login force change flow)
- Logout confirmation behavior
- Top bar implementation details (exact position, responsive behavior)

</decisions>

<specifics>
## Specific Ideas

- Login page should feel like part of the app's existing dark-theme identity
- Password change on first login should be a smooth redirect, not a confusing interruption

</specifics>

<canonical_refs>
## Canonical References

### Requirements
- `.planning/REQUIREMENTS.md` §AUTH-01 through AUTH-08 — Locked requirements for registration, login, roles, session ownership, and HITL identity

### Existing Code Concerns
- `.planning/codebase/CONCERNS.md` §Hardcoded Flask Secret Key, §No Authentication / User System — Security findings that this phase resolves
- `.planning/codebase/INTEGRATIONS.md` §Authentication & Identity — Current state (no auth) documentation
- `.planning/codebase/ARCHITECTURE.md` §Pattern Overview, §ServiceContainer — Existing DI pattern that auth service will follow

### Existing Schema & Patterns
- `database/schema.sql` — Existing DDL that new users/roles/session_shares tables join
- `services/container.py` — ServiceContainer pattern for wiring new AuthService
- `controllers/__init__.py` — Blueprint registration pattern for new AuthController
- `app.py` — Secret key hardcoding to fix, blueprint registration pattern

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- **ServiceContainer** pattern — New `AuthService` follows the same DI wiring in `services/container.py`
- **Controller blueprint pattern** — `AuthController` follows existing Flask Blueprint class pattern in `controllers/`
- **Repository pattern** — `UserRepository` follows existing `repositories/` classes (psycopg + connect() context manager)
- **SessionRepository** — Already has `get_session()` and dashboard aggregation — needs `created_by` filter extension
- **ReviewRepository** — Has `audit_log`, `score_overrides` methods that will need user FK integration

### Established Patterns
- **psycopg.connect() per operation** — No connection pooling; every repository method calls `with connect() as db:`
- **JSONB for flexible schema** — Existing pattern for complex data; users table stays relational (no JSONB needed)
- **Flask blueprint registration** in `create_app()` — AuthController added to `controllers/__init__.py` and `app.py`
- **Template rendering** — Jinja2 templates in `templates/` directory; login template follows existing pattern

### Integration Points
- `app.py:20` — Replace hardcoded `secret_key` with env var
- `app.py:23-28` — Register new `AuthController` blueprint
- `controllers/__init__.py` — Export `AuthController`
- `services/container.py` — Add `auth_service: AuthService` to `ServiceContainer`
- `controllers/review_controller.py` — Update to use `current_user` from Flask-Login
- `services/review_service.py` — Accept optional `user_id` param for audit/override operations
- `database/schema.sql` — Add `users`, `roles`, `session_shares` tables; alter `evaluation_sessions` for `created_by`
- `database/migration_004_auth.sql` — New migration file for auth schema changes
- `templates/settings.html` — Add Users tab panel
- `templates/base.html` or new top bar component — Add user info + logout

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 14-multi-instructor-accounts*
*Context gathered: 2026-07-28*
