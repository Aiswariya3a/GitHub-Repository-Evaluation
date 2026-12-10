---
phase: 14-multi-instructor-accounts
plan: 01
subsystem: database
tags: postgres, schema, migration, auth, fk, rbac
requires:
  - phase: 04-03-hitl-review
    provides: audit_log, score_overrides, review_queue tables
provides:
  - users table with email/password_hash/role_id FK
  - roles table with name/description for RBAC
  - session_shares join table for cross-user session sharing
  - created_by FK on evaluation_sessions
  - performed_by_user FK on audit_log
  - overridden_by_user FK on score_overrides
  - assigned_reviewer_user FK on review_queue
  - migration_004_auth.sql with idempotent role seeding and FK column additions
affects: plans 14-02 through 14-04 (AuthService, AuthController, RBAC gates, admin UI)
tech-stack:
  added: []
  patterns: migration naming convention (migration_NNN_name.sql), IF NOT EXISTS guards, ON CONFLICT DO NOTHING idempotency
key-files:
  created:
    - database/migration_004_auth.sql
  modified:
    - database/schema.sql
key-decisions:
  - "Backfill of existing HITL records with bootstrap admin UUID deferred to Plan 14-02 (AuthService startup), because admin UUID is only known at runtime from env vars"
  - "New FK columns (performed_by_user, overridden_by_user, assigned_reviewer_user) coexist alongside existing TEXT columns — old columns remain until application-layer migration code runs"
  - "Migration uses IF NOT EXISTS and ON CONFLICT DO NOTHING for idempotent execution on existing databases"
requirements-completed: [AUTH-05, AUTH-07, AUTH-08]
duration: 7min
completed: 2026-07-28
---

# Phase 14 Plan 01: Auth Schema Foundation Summary

**Database schema for multi-instructor accounts — users, roles, and session_shares tables with FK integration to evaluation_sessions, audit_log, score_overrides, and review_queue; plus idempotent migration script with role seeding**

## Performance

- **Duration:** 7 min
- **Started:** 2026-07-28T13:22:00Z
- **Completed:** 2026-07-28T13:28:57Z
- **Tasks:** 2 (both auto)
- **Files modified:** 2

## Accomplishments

- Added `users`, `roles`, and `session_shares` tables to schema.sql with proper FK relationships and constraints
- Added `created_by UUID REFERENCES users(id)` to `evaluation_sessions` for session ownership
- Added 5 new indexes (idx_users_email, idx_users_role, idx_session_shares_session, idx_session_shares_user, idx_sessions_created_by)
- Created `migration_004_auth.sql` with idempotent role seeding (admin + instructor via ON CONFLICT DO NOTHING)
- Added 3 new FK columns to HITL tables alongside existing TEXT columns (performed_by_user, overridden_by_user, assigned_reviewer_user)
- Backfill deferred to Plan 14-02 where admin UUID is known at AuthService startup

## Task Commits

Each task was committed atomically:

1. **Task 1: Write users, roles, and session_shares tables into schema.sql** - `5a2c967` (feat)
2. **Task 2: Create migration_004_auth.sql for backfill and FK migration** - `1c00b2f` (feat)

## Files Created/Modified

- `database/schema.sql` — Added `roles`, `users`, `session_shares` tables, `created_by` FK on `evaluation_sessions`, 5 new indexes
- `database/migration_004_auth.sql` — New migration: idempotent role seeding, FK column additions to HITL tables with IF NOT EXISTS guards

## Decisions Made

- **Deferred backfill strategy:** Existing HITL records will be backfilled with the bootstrap admin's UUID during Plan 14-02 (AuthService startup), not in the migration, because the admin UUID is only resolvable at runtime from env vars
- **Side-by-side FK columns:** New FK columns (`performed_by_user`, `overridden_by_user`, `assigned_reviewer_user`) coexist alongside the existing TEXT columns — old columns remain until application-layer migration code runs in Plan 14-02
- **Migration idempotency:** All DDL uses IF NOT EXISTS; role INSERT uses ON CONFLICT DO NOTHING — safe to run on existing databases

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- Database structures are in place for Plans 14-02 (AuthService), 14-03 (AuthController & RBAC), and 14-04 (Admin UI)
- Plan 14-02 should implement `AuthService` with:
  - Bootstrap admin account creation from `ADMIN_EMAIL`/`ADMIN_PASSWORD` env vars
  - Backfill of existing HITL records with bootstrap admin's UUID
  - Password hashing with Werkzeug `generate_password_hash`
  - Flask-Login integration

---

*Phase: 14-multi-instructor-accounts*
*Completed: 2026-07-28*
