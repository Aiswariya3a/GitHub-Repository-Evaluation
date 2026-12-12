from repositories import ReviewQueueRepository, ScoreOverrideRepository, AuditLogRepository, EvaluationRepository
from repositories.criteria import find_criterion


class ReviewService:
    def __init__(self, review_queue=None, score_overrides=None, audit_log=None, evaluations=None):
        self.review_queue = review_queue or ReviewQueueRepository()
        self.score_overrides = score_overrides or ScoreOverrideRepository()
        self.audit_log = audit_log or AuditLogRepository()
        self.evaluations = evaluations or EvaluationRepository()

    # ── Queue Management ──────────────────────────────────────────────

    def auto_queue_repository(self, repository_id, session_id, flag_reason='low_confidence', checks=None):
        """Auto-add to the review queue when the AI was unsure, or an assignment check needs the
        instructor (e.g. extra contributors on individual work), unless already queued."""
        low = self.evaluation_has_low_confidence(repository_id)
        if not low and not checks:
            return None
        existing = self.review_queue.get(repository_id, session_id)
        if existing is not None:
            return None
        if not low:
            flag_reason = 'assignment_check'
        entry = self.review_queue.add(repository_id, session_id, flag_reason)
        reasons = (['low-confidence criteria'] if low else []) + [c.get('title', '') for c in checks or []]
        self.audit_log.append(
            repository_id, session_id, 'auto_queued',
            old_value='', new_value=flag_reason,
            reasoning='Auto-queued: ' + '; '.join(reasons),
            performed_by='system',
        )
        return entry

    def start_review(self, repository_id, session_id, user_id=None):
        ok = self.review_queue.set_status(repository_id, session_id, 'in_review', reviewer=user_id)
        if ok:
            self.audit_log.append(
                repository_id, session_id, 'review_started',
                old_value='pending', new_value='in_review',
                reasoning='', performed_by=str(user_id) if user_id else 'instructor',
                user_id=user_id,
            )
        return ok

    def complete_review(self, repository_id, session_id, user_id=None):
        ok = self.review_queue.set_status(repository_id, session_id, 'reviewed', reviewer=user_id)
        if ok:
            self.audit_log.append(
                repository_id, session_id, 'review_completed',
                old_value='in_review', new_value='reviewed',
                reasoning='', performed_by=str(user_id) if user_id else 'instructor',
                user_id=user_id,
            )
        return ok

    def list_queue(self, session_id, status=None):
        return self.review_queue.list_by_session(session_id, status)

    def pending_count(self, session_id):
        return self.review_queue.pending_count(session_id)

    def get_queue_entry(self, repository_id, session_id):
        return self.review_queue.get(repository_id, session_id)

    # ── Score Overrides ───────────────────────────────────────────────

    def override_score(self, repository_id, session_id, criterion_key,
                       overridden_score, reasoning, user_id=None):
        eval_result = self.evaluations.get_evaluation_result(repository_id, session_id)
        entry = find_criterion((eval_result or {}).get("criterion_results") or [], criterion_key)
        if entry is None:
            raise ValueError(f"Unknown criterion: {criterion_key}")
        maximum = entry.get("max_score")
        if overridden_score < 0 or (maximum is not None and overridden_score > float(maximum)):
            raise ValueError(f"Score must be between 0 and {float(maximum or 0):g} for this criterion.")
        original_score = float(entry.get("score") or 0)
        performed_by = str(user_id) if user_id else 'instructor'
        record = self.score_overrides.create(
            repository_id, session_id, criterion_key,
            original_score, overridden_score, reasoning, performed_by,
            user_id=user_id,
        )
        self.audit_log.append(
            repository_id, session_id, 'score_override',
            old_value=str(original_score),
            new_value=str(overridden_score),
            reasoning=reasoning,
            performed_by=performed_by,
            user_id=user_id,
        )
        self.evaluations.apply_override(
            repository_id, session_id, criterion_key, overridden_score,
        )
        return record

    def get_overrides(self, repository_id, session_id):
        return self.score_overrides.list_by_repository(repository_id, session_id)

    # ── Audit ─────────────────────────────────────────────────────────

    def get_audit_trail(self, repository_id, session_id):
        return self.audit_log.list_by_repository(repository_id, session_id)

    def get_all_audit_logs(self, session_id=None, action=None, limit=50, offset=0):
        return self.audit_log.list_all(session_id, action, limit, offset)

    def get_distinct_actions(self):
        return self.audit_log.distinct_actions()

    def has_review_override(self, repository_id, session_id):
        overrides = self.score_overrides.list_by_repository(repository_id, session_id)
        return len(overrides) > 0

    # ── Helpers ───────────────────────────────────────────────────────

    def evaluation_has_low_confidence(self, repository_id):
        """Check if evaluation_results has a non-null, non-empty low_confidence_criteria."""
        from database import connect
        with connect() as db:
            row = db.execute("""
                SELECT low_confidence_criteria FROM evaluation_results
                WHERE repository_id=%s
                ORDER BY evaluation_completed_at DESC LIMIT 1
            """, (repository_id,)).fetchone()
        if row is None:
            return False
        lcc = row.get("low_confidence_criteria")
        if lcc is None:
            return False
        if isinstance(lcc, (list, tuple)):
            return len(lcc) > 0
        if isinstance(lcc, str):
            return bool(lcc.strip())
        return bool(lcc)

    def needs_review(self, repository_id, session_id):
        """Check if repository has a review_queue entry with status != 'reviewed'."""
        entry = self.review_queue.get(repository_id, session_id)
        if entry is None:
            return False
        return entry.get("status") != "reviewed"
