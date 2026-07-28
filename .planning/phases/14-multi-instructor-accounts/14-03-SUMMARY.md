---
phase: 14-multi-instructor-accounts
plan: 03
subsystem: auth, sessions, reviews
tags: flask-login, route-protection, session-ownership, hitl-identity, authorization
requires:
  - phase: 14-01-auth-schema
    provides: users, roles, session_shares tables; migration_004_auth.sql
  - phase: 14-02-auth-backend
    provides: UserRepository, AuthService, Flask-Login integration, login/logout endpoints
provides:
  - @login_required protection on all 16 session routes
  - @login_required protection on all 6 review routes
  - session_context() access check (403 for unauthorized access to other instructors' sessions)
  - SessionRepository.list_by_user() filtering by created_by + session_shares
  - SessionService.list_sessions() with optional user_id/is_admin params
  - GET /api/sessions returns filtered list for non-admin users
  - ReviewService methods accept user_id for HITL identity integration
  - ReviewController auto-injects current_user.id (no user_id from request body)
  - AuditLogRepository and ScoreOverrideRepository populate FK columns (performed_by_user, overridden_by_user)
affects: plans 14-04 (admin UI, login template, session sharing UI)
tech-stack:
  added: []
  patterns: "@login_required decorator, user-aware repository filtering, auto-injected user identity via Flask-Login current_user"
key-files:
  modified:
    - repositories/session_repository.py
    - services/session_service.py
    - controllers/session_controller.py
    - controllers/common.py
    - repositories/review_repository.py
    - services/review_service.py
    - controllers/review_controller.py
  created: []
key-decisions:
  - "session_context() checks user access at entry point — centralized enforcement for all session detail views (T-14-09)"
  - "list_by_user uses LEFT JOIN session_shares to include shared sessions — instructors see own + shared, not ALL (D-25)"
  - "ReviewService methods retain backward compat via optional user_id=None — auto-queue continues using 'system'"
  - "Repository methods populate BOTH old TEXT and new FK columns during transition — existing records unaffected"
  - "Admin bypass explicit via is_admin flag on all access checks — admin calls self.list() which returns all (D-14)"
duration: 10min
completed: 2026-07-28
---

# Phase 14 Plan 03: Route Protection, Session Ownership & HITL Identity Summary

**Added route protection via @login_required on all session and review endpoints, user-aware session filtering (instructors see own + shared sessions, admin sees all), and auto-injected HITL identity (current_user.id replaces hardcoded 'instructor' in review/audit operations).**

## Performance

- **Duration:** 10 min
- **Started:** 2026-07-28T14:10:00Z
- **Completed:** 2026-07-28T14:20:00Z
- **Tasks:** 3 (all auto)
- **Files modified:** 7
- **Commits:** 3

## Accomplishments

### Task 1: Session ownership filtering (SessionRepository + SessionService)

- **SessionRepository.list_by_user(user_id, is_admin=False)** — Admin sees all sessions via `self.list()`; instructors see sessions where `s.created_by=%s OR sh.user_id=%s` via `LEFT JOIN session_shares`
- **SessionRepository.user_can_access_session(session_id, user_id, is_admin=False)** — Returns `True` for admin; for instructors, checks `created_by` or `session_shares` with `LIMIT 1`
- **SessionService.list_sessions(user_id=None, is_admin=False)** — If `user_id` provided, delegates to `list_by_user`; otherwise falls back to `list()` (backward compatible)
- **SessionService.can_access(session_id, user_id, is_admin)** — Proxy to repository access check

### Task 2: @login_required on routes + user-aware session_context()

- Added `from flask_login import login_required, current_user` to `session_controller.py`
- Decorated all 16 session routes with `@login_required`:
  - Page routes: dashboard, sessions_page, reports_page, reviews_page, audit_page, analytics_page, settings_page, detail
  - API routes: list_api, create_api, detail_api, dashboard_api, audit_api, system_status_api, update_api, delete_api
- **list_api** now filters by `current_user`: admin sees all via `list_sessions()`, instructor sees own+shared via `list_sessions(current_user.id, False)`
- Added `from flask_login import current_user` to `common.py` for `session_context()` access check
- **session_context()** now checks `container.sessions.can_access(session_id, current_user.id, current_user.is_admin())` — unauthorized access returns 403 (T-14-09)

### Task 3: HITL identity integration

- **ReviewQueueRepository.add()** — accepts optional `user_id` to populate `assigned_reviewer_user`
- **ReviewQueueRepository.set_status()** — accepts optional `reviewer` to populate `assigned_reviewer_user`
- **ScoreOverrideRepository.create()** — accepts optional `user_id` to populate `overridden_by_user` (alongside `overridden_by` text column)
- **AuditLogRepository.append()** — accepts optional `user_id` to populate `performed_by_user` (alongside `performed_by` text column)
- **ReviewService** — `start_review`, `complete_review`, `override_score` accept `user_id` parameter (default `None`), pass it to repository methods; auto-queue keeps `performed_by='system'`
- **ReviewController** — `@login_required` on all 6 endpoints; `submit_override` no longer reads `performed_by` from request body; all methods pass `current_user.id` as `user_id`

## Task Commits

| # | Task | Type | Commit | Files |
|---|------|------|--------|-------|
| 1 | Session ownership filtering | feat | `fb9150d` | `repositories/session_repository.py`, `services/session_service.py` |
| 2 | @login_required + session_context() access check | feat | `fdd5794` | `controllers/session_controller.py`, `controllers/common.py` |
| 3 | HITL identity integration | feat | `bd49ff5` | `repositories/review_repository.py`, `services/review_service.py`, `controllers/review_controller.py` |

## Files Modified

- **`repositories/session_repository.py`** — Added `list_by_user()` and `user_can_access_session()` methods with session_shares join
- **`services/session_service.py`** — Added `user_id`/`is_admin` params to `list_sessions()`, added `can_access()` proxy method
- **`controllers/session_controller.py`** — Added flask_login import, @login_required on 16 routes, user-aware filtering in `list_api`
- **`controllers/common.py`** — Added flask_login `current_user` import, access check in `session_context()` with abort(403)
- **`repositories/review_repository.py`** — Added `user_id`/`reviewer` params to `add()`, `set_status()`, `create()`, `append()` for FK column population
- **`services/review_service.py`** — Updated `start_review`, `complete_review`, `override_score` to accept `user_id` parameter
- **`controllers/review_controller.py`** — Added flask_login import, @login_required on 6 endpoints, auto-injected `current_user.id`

## Deviations from Plan

None — plan executed exactly as written.

## Threat Surface Scan

| Flag | File | Description |
|------|------|-------------|
| threat_flag: auth_enforcement | controllers/session_controller.py | All 16 routes now @login_required — unauthenticated users redirected to /login |
| threat_flag: auth_enforcement | controllers/review_controller.py | All 6 review routes now @login_required — unauthenticated users redirected to /login |
| threat_flag: access_control | controllers/common.py | session_context() aborts 403 for unauthorized session access (T-14-09) |
| threat_flag: access_control | repositories/session_repository.py | list_by_user filters by created_by + session_shares (T-14-10) |
| threat_flag: identity_injection | controllers/review_controller.py | current_user.id auto-injected — no user_id from request body (T-14-11) |
| threat_flag: admin_bypass | repositories/session_repository.py | Admin bypasses all ownership filters via is_admin flag (T-14-12 — accepted) |

All threat flags are consistent with the plan's `<threat_model>` — no unmitigated surface introduced.

## Self-Check: PASSED

- [x] All 16 session routes decorated with @login_required
- [x] session_context() checks user access; returns 403 for unauthorized access
- [x] GET /api/sessions returns filtered list for non-admin users
- [x] SessionRepository.list_by_user filters by created_by + session_shares
- [x] ReviewController.submit_override no longer reads performed_by from request body
- [x] ReviewService passes current_user.id to audit_log/score_overrides operations
- [x] AuditLogRepository.append accepts user_id for performed_by_user column
- [x] All 6 review routes protected with @login_required
- [x] ScoreOverrideRepository.create accepts user_id for overridden_by_user column
- [x] ReviewQueueRepository.set_status accepts reviewer for assigned_reviewer_user column
- [x] 3 atomic commits — each task committed individually

---

*Phase: 14-multi-instructor-accounts*
*Completed: 2026-07-28*
