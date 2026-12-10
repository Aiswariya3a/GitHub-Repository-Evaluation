# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v4.0 — Human-in-the-Loop Review

**Shipped:** 2026-07-28
**Phases:** 3 (11-13) | **Plans:** 6 | **Commits:** 27

### What Was Built
- HITL database schema (review_queue, score_overrides, audit_log) with repository layer
- ReviewService orchestrator with 6 REST API endpoints and auto-queue on evaluation
- Review dashboard page with stats grid, session/status filters, and data table
- Review panel on repository detail with score override controls and audit trail timeline
- Dashboard and leaderboard review badges across activity feed and session cards
- Full audit log page with color-coded action badges and filtering

### What Worked
- Vertical slice approach (schema → service → API → UI per phase) kept each plan self-contained and testable
- Auto-queue pattern with try/except ensured evaluation completion was never blocked by queue logic
- Reusing existing patterns (ServiceContainer, session_context(), repository classes) reduced integration friction

### What Was Inefficient
- No formal REQUIREMENTS.md meant accomplishments were documented retroactively in summaries
- Branch divergence (v4.0-hitl-review vs main) added cleanup overhead at close

### Patterns Established
- Best-effort auto-queue pattern for side-effects that should not block primary workflow
- Append-only audit_log as standard for compliance-oriented data
- Review panel with per-criterion score override controls as reusable interaction pattern

### Key Lessons
1. Start each milestone with a REQUIREMENTS.md — retroactive documentation is slower and less precise
2. Keep feature branches short-lived to avoid divergence with main

### Cost Observations
- Model mix: 100% deepseek-v4-flash-free
- Sessions: Multiple sessions across 4 days (2026-07-18 to 2026-07-22)
- Notable: Small model (flash-free tier) handled full-stack work efficiently with minimal re-prompting

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Phases | Plans | Key Change |
|-----------|--------|-------|------------|
| v1.0 | 4 | 12 | Initial pipeline build with planning-driven phases |
| v2.0 | 1 | 4 | Frontend dashboard as single focused phase |
| v3.0 | 5 | direct | Direct-ship without formal plans (retroactively documented) |
| v4.0 | 3 | 6 | Return to planning-driven approach with full plans+summaries |

### Top Lessons (Verified Across Milestones)

1. Planning-driven phases (plans + summaries) produce better documentation than direct commits
2. Small, focused phases (2 plans each) are easier to execute than large phases (4 plans)
