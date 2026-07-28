# Roadmap: Multi-Agent SLM Evaluation Pipeline

**Core Value:** Accurately evaluate student code against any instructor-defined rubric using a modular, rubric-agnostic pipeline of specialized SLM agents — where every evaluation is reproducible, evidence-based, and debugging is straightforward.

## Milestones

- ✅ **v1.0 SLM Pipeline Replacement** — Phases 1-4 (shipped 2026-07-12)
- ✅ **v2.0 Frontend Dashboard** — Phase 5 (shipped 2026-07-13)
- ✅ **v3.0 Executive AI Dashboard & Async Evaluation** — Phases 6-10 (shipped 2026-07-18)
- ✅ **v4.0 Human-in-the-Loop Review** — Phases 11-13 (shipped 2026-07-28)
- 🚧 **v5.0 Bulk Import, Auth & Backend Optimization** — Phases 14-16 (in progress)

## Phases

<details>
<summary>✅ v1.0 SLM Pipeline Replacement (Phases 1-4) — SHIPPED 2026-07-12</summary>

- [x] Phase 1: Ingestion Pipeline (3/3 plans) — completed 2026-07-07
- [x] Phase 2: Evaluation Pipeline (4/4 plans) — completed 2026-07-12
- [x] Phase 3: Cleanup & Testing (4/4 plans) — completed 2026-07-12
- [x] Phase 4: Gap Closure (1/1 plan) — completed 2026-07-12

</details>

<details>
<summary>✅ v2.0 Frontend Dashboard (Phase 5) — SHIPPED 2026-07-13</summary>

- [x] Plan 01: Fix PDF report generation pipeline — completed 2026-07-13
- [x] Plan 02: Ingestion snapshot + evaluation detail tabs — completed 2026-07-13
- [x] Plan 03: Plagiarism results + JS extraction + analytics enhancement — completed 2026-07-13
- [x] Plan 04: CSS organization + UX polish — completed 2026-07-13

</details>

<details>
<summary>✅ v3.0 Executive AI Dashboard & Async Evaluation (Phases 6-10) — SHIPPED 2026-07-18</summary>

- [x] Phase 6: Collaboration Analytics & GitHub Metadata Enrichment — completed 2026-07-17
- [x] Phase 7: Code Quality / AI Assessment Report Redesign — completed 2026-07-17
- [x] Phase 8: Executive Dashboard (Overview Tab) Redesign — completed 2026-07-17
- [x] Phase 9: Async Evaluation & Real-time Progress Tracking — completed 2026-07-17
- [x] Phase 10: Settings, Light Mode, Command Palette, Dashboard Redesign & Global UX — completed 2026-07-18

</details>

<details>
<summary>✅ v4.0 Human-in-the-Loop Review (Phases 11-13) — SHIPPED 2026-07-28</summary>

- [x] Phase 11: HITL Data Model & Backend — Review queue schema, API endpoints, backend services — completed 2026-07-18
- [x] Phase 12: Review Dashboard & UI — Reviewer dashboard, review workflow interface, score override controls — shipped 2026-07-18
- [x] Phase 13: Audit Trail, Badges & Roles — Audit log, visual badges, report notes, instructor/admin distinction — completed 2026-07-21

</details>

<details open>
<summary>🚧 v5.0 Bulk Import, Auth & Backend Optimization (Phases 14-16) — IN PROGRESS</summary>

- [ ] Phase 14: Multi-Instructor Accounts & RBAC (4 plans)
  - [ ] 14-01-PLAN.md — Auth schema + migration (users, roles, session_shares, HITL FK)
  - [ ] 14-02-PLAN.md — Auth backend: UserRepository, AuthService, AuthController, Flask-Login
  - [ ] 14-03-PLAN.md — Route protection, session ownership filtering, HITL identity integration
  - [ ] 14-04-PLAN.md — Login page, top bar, Settings Users tab, admin user management, session sharing UI
- [ ] Phase 15: Bulk CSV Import with Preview & Error Handling (0 plans)
- [ ] Phase 16: Backend Evaluation Optimization (0 plans)

</details>

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|---------------|--------|-----------|
| 1. Ingestion Pipeline | v1.0 | 3/3 | Complete | 2026-07-07 |
| 2. Evaluation Pipeline | v1.0 | 4/4 | Complete | 2026-07-12 |
| 3. Cleanup & Testing | v1.0 | 4/4 | Complete | 2026-07-12 |
| 4. Gap Closure | v1.0 | 1/1 | Complete | 2026-07-12 |
| 5. Frontend Dashboard | v2.0 | 4/4 | Complete | 2026-07-13 |
| 6. Collaboration Analytics | v3.0 | direct | Complete | 2026-07-17 |
| 7. Code Quality Redesign | v3.0 | direct | Complete | 2026-07-17 |
| 8. Overview Redesign | v3.0 | direct | Complete | 2026-07-17 |
| 9. Async Evaluation | v3.0 | direct | Complete | 2026-07-17 |
| 10. Settings/Light Mode/UX | v3.0 | direct | Complete | 2026-07-18 |
| 11. HITL Data Model & Backend | v4.0 | 2/2 | Complete | 2026-07-18 |
| 12. Review Dashboard & UI | v4.0 | 2/2 | Complete | 2026-07-18 |
| 13. Audit Trail, Badges & Roles | v4.0 | 2/2 | Complete | 2026-07-21 |
| 14. Multi-Instructor Accounts | v5.0 | 0/4 | Planning | — |
| 15. Bulk CSV Import | v5.0 | 0/0 | Planning | — |
| 16. Backend Optimization | v5.0 | 0/0 | Planning | — |

## Coverage Map

| Category | Requirements | Phase |
|----------|-------------|-------|
| Ingestion Pipeline | ING-01 through ING-08 | Phase 1 |
| Capability Extraction Agents | AGN-01 through AGN-06 | Phase 2 |
| Rubric Evaluation | EVA-01 through EVA-07 | Phase 2 |
| Feedback Generation | FDB-01 through FDB-03 | Phase 2 |
| Orchestrator | ORC-01 through ORC-07 | Phase 2 |
| Ollama Integration | OLL-01 through OLL-05 | Phase 2 |
| Testing | TST-01 through TST-04 | Phase 3 |
| Cleanup | CLN-01 through CLN-05 | Phase 3 |

**Coverage:** 45/45 v1 requirements mapped ✓

## Archive

Full milestone details:
- [v1.0 SLM Pipeline Replacement](milestones/v1.0-ROADMAP.md)
- [v2.0 Frontend Dashboard](milestones/v2.0-ROADMAP.md)
- [v3.0 Executive AI Dashboard & Async Evaluation](milestones/v3.0-ROADMAP.md)
- [v4.0 Human-in-the-Loop Review](milestones/v4.0-ROADMAP.md) *(shipped 2026-07-28)*
- [v5.0 Bulk Import, Auth & Backend Optimization](milestones/v5.0-ROADMAP.md) *(in progress)*
