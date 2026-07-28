-- Migration 004: Auth Schema — Roles seeding + HITL FK columns
-- Part of Phase 14: Multi-Instructor Accounts
-- Idempotent: all statements use IF NOT EXISTS or ON CONFLICT DO NOTHING

-- Step 1: Seed roles (idempotent)
INSERT INTO roles (name, description) VALUES
    ('admin', 'Administrator with full system access'),
    ('instructor', 'Instructor with access to own sessions and shared sessions')
ON CONFLICT (name) DO NOTHING;

-- Step 2: Add FK columns to HITL tables (per D-20)
-- New columns coexist alongside existing TEXT columns until backfill

-- audit_log: new performed_by_user column
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS performed_by_user UUID REFERENCES users(id);

-- score_overrides: new overridden_by_user column
ALTER TABLE score_overrides ADD COLUMN IF NOT EXISTS overridden_by_user UUID REFERENCES users(id);

-- review_queue: new assigned_reviewer_user column
ALTER TABLE review_queue ADD COLUMN IF NOT EXISTS assigned_reviewer_user UUID REFERENCES users(id);

-- Step 3 (deferred): Backfill of existing records with bootstrap admin's UUID
-- happens in Plan 02 when AuthService initializes the admin account on first startup,
-- because the admin's UUID is only known at that point.
--
-- See: AuthService._bootstrap_admin() in Plan 14-02
