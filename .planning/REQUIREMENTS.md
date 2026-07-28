# Requirements: Automated GitHub Repository Evaluation

**Defined:** 2026-07-28
**Core Value:** Accurately evaluate student code against any instructor-defined rubric using a modular, rubric-agnostic pipeline of specialized SLM agents — where every evaluation is reproducible, evidence-based, and debugging is straightforward.

## v1 Requirements

### Bulk CSV Import

- [ ] **CSV-01**: User can download a CSV template with correct column headers (repo_url, roll_number)
- [ ] **CSV-02**: User can upload a CSV file via drag-drop or file picker in the browser
- [ ] **CSV-03**: System parses the CSV and shows a preview of rows before importing
- [ ] **CSV-04**: System validates each row — invalid URLs, missing roll numbers, and duplicate repos are flagged inline
- [ ] **CSV-05**: User can retry failed rows after fixing issues without re-uploading the entire file
- [ ] **CSV-06**: Imported repos are added to the session with correct roll number and repo URL metadata

### Multi-Instructor Accounts & RBAC

- [ ] **AUTH-01**: User can register with email and password
- [ ] **AUTH-02**: User can log in and log out
- [ ] **AUTH-03**: User session persists across browser refresh (Flask-Login)
- [ ] **AUTH-04**: Routes are protected — unauthenticated users are redirected to login
- [ ] **AUTH-05**: Two roles exist: admin and instructor
- [ ] **AUTH-06**: Admin users can manage (invite, disable) instructor accounts
- [ ] **AUTH-07**: Sessions are owned by a user — instructors see only their own sessions
- [ ] **AUTH-08**: HITL review `performed_by` field uses real user identity instead of hardcoded text

### Backend Evaluation Optimization

- [ ] **JOB-01**: User can cancel a running evaluation
- [ ] **JOB-02**: User can re-queue a failed evaluation for retry
- [ ] **JOB-03**: System tracks job status (pending, running, cancelled, failed, completed) per repository
- [ ] **JOB-04**: User can bulk re-evaluate all failed repositories in a session
- [ ] **JOB-05**: Progress polling shows current pipeline step with accurate percentage

## v2 Requirements

None deferred.

## Out of Scope

| Feature | Reason |
|---------|--------|
| OAuth/SSO login | Email/password sufficient for instructor-scale deployment |
| Email notifications | Requires external SMTP service — defer to v6.0 |
| Celery/RQ migration | Background threads sufficient for current scale; job lifecycle can be managed without full task queue |
| User profile pages | Not needed — account management limited to login/password/reset |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| CSV-01 | Phase 15 | Pending |
| CSV-02 | Phase 15 | Pending |
| CSV-03 | Phase 15 | Pending |
| CSV-04 | Phase 15 | Pending |
| CSV-05 | Phase 15 | Pending |
| CSV-06 | Phase 15 | Pending |
| AUTH-01 | Phase 14 | Pending |
| AUTH-02 | Phase 14 | Pending |
| AUTH-03 | Phase 14 | Pending |
| AUTH-04 | Phase 14 | Pending |
| AUTH-05 | Phase 14 | Pending |
| AUTH-06 | Phase 14 | Pending |
| AUTH-07 | Phase 14 | Pending |
| AUTH-08 | Phase 14 | Pending |
| JOB-01 | Phase 16 | Pending |
| JOB-02 | Phase 16 | Pending |
| JOB-03 | Phase 16 | Pending |
| JOB-04 | Phase 16 | Pending |
| JOB-05 | Phase 16 | Pending |

**Coverage:**
- v1 requirements: 19 total
- Mapped to phases: 19
- Unmapped: 0 ✓

---

*Requirements defined: 2026-07-28*
*Last updated: 2026-07-28 after initial definition*
