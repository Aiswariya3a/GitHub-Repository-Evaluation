# Phase 14: Multi-Instructor Accounts & RBAC - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-28
**Phase:** 14-Multi-Instructor Accounts & RBAC
**Areas discussed:** Registration model, Password & security, Role/permission model, Session ownership migration, HITL identity integration, Auth routes & nav, API session filtering, Admin user management UI

---

## Registration Model

| Option | Description | Selected |
|--------|-------------|----------|
| Admin-only invite | Admin creates accounts or sends invite links | ✓ |
| Open registration | Anyone with the URL can register | |
| Hybrid | Admin invites by default, toggle for open registration | |

**User's choice:** Admin-only invite
**Notes:** Instructors must be created by admin. No self-signup.

| Option | Description | Selected |
|--------|-------------|----------|
| Email invite (SMTP) | Admin enters email, system sends signup link | |
| Direct account creation | Admin creates account directly, shares credentials | ✓ |

**User's choice:** Direct account creation — no SMTP dependency

| Option | Description | Selected |
|--------|-------------|----------|
| Soft-disable (is_active flag) | User cannot log in, data preserved | ✓ |
| Hard delete | Permanently deletes user | |

**User's choice:** Soft-disable with is_active flag
**Notes:** Sessions remain and admin can reassign them.

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal (email + password + roles) | Just the essentials | |
| Extended (name, department, etc.) | Add name, department for audit trails | ✓ |

**User's choice:** Extended profile (name, department)

| Option | Description | Selected |
|--------|-------------|----------|
| Keep sessions, admin can reassign | Sessions remain as-is | ✓ |
| Auto-reassign to admin on disable | Sessions moved automatically | |

**User's choice:** Keep sessions, admin reassigns manually

| Option | Description | Selected |
|--------|-------------|----------|
| Settings page — Users tab | Users management in existing Settings | ✓ |
| Dedicated /admin/users page | Separate admin nav entry | |

**User's choice:** Settings page Users tab

| Option | Description | Selected |
|--------|-------------|----------|
| Env var bootstrap (ADMIN_EMAIL/PASSWORD) | First admin via env vars | ✓ |
| First-run setup wizard | Admin creation form on first visit | |

**User's choice:** Env var bootstrap

| Option | Description | Selected |
|--------|-------------|----------|
| Admin sets temp password, force change on login | Instructor changes on first login | ✓ |
| Admin sets permanent password | Instructor logs in directly | |

**User's choice:** Temp password, force change on login

| Option | Description | Selected |
|--------|-------------|----------|
| Single admin (bootstrap only) | Only the bootstrap admin | ✓ |
| Multiple admins allowed | Admin can promote others | |

**User's choice:** Single admin only

---

## Password & Security

| Option | Description | Selected |
|--------|-------------|----------|
| Werkzeug (pbkdf2:sha256) | Built-in, no extra deps | ✓ |
| bcrypt | Industry standard, extra dep | |
| Argon2 | Modern NIST-standard, extra dep | |

**User's choice:** Werkzeug built-in hashing

| Option | Description | Selected |
|--------|-------------|----------|
| None (min length 6+) | No rules | |
| Moderate (8+ chars, mixed case + digit) | Common standard | ✓ |
| Strict (12+ chars, all types) | Most secure | |

**User's choice:** Moderate complexity

| Option | Description | Selected |
|--------|-------------|----------|
| Admin-reset only | Admin sets new temp password | ✓ |
| Self-service forgot password (email) | Requires SMTP | |
| No reset — recreate account | Simplest | |

**User's choice:** Admin-reset only (no SMTP dependency)

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — move to env var (FLASK_SECRET_KEY) | Fix hardcoded key | ✓ |
| No — defer | Leave as-is | |

**User's choice:** Fix secret key via FLASK_SECRET_KEY env var

| Option | Description | Selected |
|--------|-------------|----------|
| Browser session (expires on close) | Session cookie | ✓ |
| Persistent (remember-me, 30 day) | Stays logged in | |

**User's choice:** Browser session only

---

## Role & Permission Model

| Option | Description | Selected |
|--------|-------------|----------|
| Admin = instructor + user mgmt + full visibility | Full admin powers | ✓ |
| Admin = user management only | No global session view | |

**User's choice:** Admin has full visibility + user management

| Option | Description | Selected |
|--------|-------------|----------|
| is_admin boolean flag | Simple, not extensible | |
| Roles table (extensible) | Future-proof for more roles | ✓ |

**User's choice:** Roles table

| Option | Description | Selected |
|--------|-------------|----------|
| Role-level check only | admin/instructor check in decorator | ✓ |
| Granular permissions per action | Each action has own permission | |

**User's choice:** Role-level check only

| Option | Description | Selected |
|--------|-------------|----------|
| Decorator per route (@login_required) | Explicit per route | ✓ |
| Global before_request (opt-out) | All routes auth by default | |

**User's choice:** Decorator per route

---

## Session Ownership Migration

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-assign all to bootstrap admin | Automatic migration | ✓ |
| Leave unowned — admin sees all | No ownership change | |
| Manual assignment per session | Most flexible | |

**User's choice:** Auto-assign to bootstrap admin

| Option | Description | Selected |
|--------|-------------|----------|
| Single-owner only | No sharing | |
| Optional session sharing (admin-managed) | Share via admin | ✓ |

**User's choice:** Admin-managed session sharing

| Option | Description | Selected |
|--------|-------------|----------|
| View-only access | Read results only | |
| Full collaborator access | Same as owner | ✓ |

**User's choice:** Full collaborator access

---

## HITL Identity Integration

| Option | Description | Selected |
|--------|-------------|----------|
| FK to users.id — backfill with admin ID | Clean, long-term | ✓ |
| Keep TEXT, fill with name going forward | Dual system | |

**User's choice:** FK to users.id, backfill with admin

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — FK for both too | score_overrides + review_queue | ✓ |
| Audit_log only for now | Partial migration | |

**User's choice:** FK for all three tables (audit_log, score_overrides, review_queue)

| Option | Description | Selected |
|--------|-------------|----------|
| Display name | Clean display | ✓ |
| Email | Precise identification | |
| Both — name (email) | Most informative | |

**User's choice:** Display name

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — auto-inject from session | Clean, automatic | ✓ |
| Pass explicitly from controller | Explicit data flow | |

**User's choice:** Auto-inject from Flask session

---

## Auth Routes & Nav

| Option | Description | Selected |
|--------|-------------|----------|
| /login, /logout, /settings/users tab | Settings tab pattern | ✓ |
| /login, /logout, /admin/users | Dedicated admin route | |

**User's choice:** Settings page Users tab

| Option | Description | Selected |
|--------|-------------|----------|
| Sidebar header (user name + logout) | Standard sidebar pattern | |
| Top bar (user info, role badge, logout) | Separated from nav | ✓ |

**User's choice:** Top bar

---

## API Session Filtering

| Option | Description | Selected |
|--------|-------------|----------|
| created_by filter on existing endpoints | Controller filters by user | ✓ |
| Query param filter | ?user_id= param | |

**User's choice:** created_by filter in controller/service

---

## Admin User Management UI

| Option | Description | Selected |
|--------|-------------|----------|
| User table + inline invite form + disable toggle | Feature-rich tab | ✓ |
| Minimal list with invite button | Simple list | |

**User's choice:** Table with inline form + disable toggle

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal card — email + password | Simple login | |
| Branded login with app identity | Polished login | ✓ |

**User's choice:** Branded login page

| Option | Description | Selected |
|--------|-------------|----------|
| session_shares join table + Share button | Separate sharing infrastructure | ✓ |
| Multi-owner field on evaluation_sessions | Simpler, no join table | |

**User's choice:** session_shares join table + Share button in UI

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal profile fields + roles FK | Essential columns only | ✓ |
| Extended — with timestamps + force_password_change | More fields | |

**User's choice:** Minimal profile fields + roles FK (with created_at/updated_at)

---

## OpenCode's Discretion

- Login page exact styling/layout details
- Session sharing UI component (Share button placement, user picker pattern)
- Error message wording and flash message styling
- Password change form design (first-login force change flow)
- Logout confirmation behavior
- Top bar exact implementation (position, responsive behavior)

## Deferred Ideas

None.
