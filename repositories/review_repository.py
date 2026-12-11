from database import connect


class ReviewQueueRepository:
    def add(self, repository_id, session_id, flag_reason='low_confidence', user_id=None):
        with connect() as db:
            if user_id:
                return db.execute("""
                    INSERT INTO review_queue(repository_id, session_id, flag_reason, assigned_reviewer_user)
                    VALUES (%s, %s, %s, %s)
                    RETURNING *
                """, (repository_id, session_id, flag_reason, user_id)).fetchone()
            return db.execute("""
                INSERT INTO review_queue(repository_id, session_id, flag_reason)
                VALUES (%s, %s, %s)
                RETURNING *
            """, (repository_id, session_id, flag_reason)).fetchone()

    def get(self, repository_id, session_id):
        with connect() as db:
            return db.execute("""
                SELECT * FROM review_queue
                WHERE repository_id=%s AND session_id=%s
            """, (repository_id, session_id)).fetchone()

    def list_by_session(self, session_id, status=None):
        with connect() as db:
            if status:
                return db.execute("""
                    SELECT rq.*, r.roll_number, r.repo_url, r.evaluation_status, er.normalized_to_20 AS mark
                    FROM review_queue rq
                    JOIN repositories r ON r.id = rq.repository_id
                    LEFT JOIN evaluation_results er ON er.repository_id = rq.repository_id AND er.session_id = rq.session_id
                    WHERE rq.session_id=%s AND rq.status=%s
                    ORDER BY rq.created_at DESC
                """, (session_id, status)).fetchall()
            return db.execute("""
                SELECT rq.*, r.roll_number, r.repo_url, r.evaluation_status, er.normalized_to_20 AS mark
                FROM review_queue rq
                JOIN repositories r ON r.id = rq.repository_id
                LEFT JOIN evaluation_results er ON er.repository_id = rq.repository_id AND er.session_id = rq.session_id
                WHERE rq.session_id=%s
                ORDER BY rq.created_at DESC
            """, (session_id,)).fetchall()

    def set_status(self, repository_id, session_id, status, reviewer=None):
        with connect() as db:
            if reviewer:
                return bool(db.execute("""
                    UPDATE review_queue SET status=%s, updated_at=now(), assigned_reviewer_user=%s
                    WHERE repository_id=%s AND session_id=%s
                """, (status, reviewer, repository_id, session_id)).rowcount)
            return bool(db.execute("""
                UPDATE review_queue SET status=%s, updated_at=now()
                WHERE repository_id=%s AND session_id=%s
            """, (status, repository_id, session_id)).rowcount)

    def pending_count(self, session_id):
        with connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS count FROM review_queue
                WHERE session_id=%s AND status<>'reviewed'
            """, (session_id,)).fetchone()
            return row["count"]

    def pending_for_user(self, user_id, is_admin=False):
        """Queue entries not yet reviewed, in sessions this user can open."""
        if is_admin:
            return self.total_pending()
        with connect() as db:
            return db.execute("""
                SELECT COUNT(*) AS count FROM review_queue rq
                JOIN evaluation_sessions s ON s.id = rq.session_id
                WHERE rq.status <> 'reviewed' AND (s.created_by = %s OR EXISTS (
                    SELECT 1 FROM session_shares sh WHERE sh.session_id = s.id AND sh.user_id = %s))
            """, (user_id, user_id)).fetchone()["count"]

    def total_pending(self):
        with connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS count FROM review_queue
                WHERE status<>'reviewed'
            """).fetchone()
            return row["count"]

    def remove(self, repository_id, session_id):
        with connect() as db:
            return bool(db.execute("""
                DELETE FROM review_queue
                WHERE repository_id=%s AND session_id=%s
            """, (repository_id, session_id)).rowcount)


class ScoreOverrideRepository:
    def create(self, repository_id, session_id, criterion_key, original_score,
               overridden_score, reasoning, overridden_by='instructor', user_id=None):
        with connect() as db:
            if user_id:
                return db.execute("""
                    INSERT INTO score_overrides(
                        repository_id, session_id, criterion_key,
                        original_score, overridden_score, reasoning,
                        overridden_by, overridden_by_user
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                """, (
                    repository_id, session_id, criterion_key,
                    original_score, overridden_score, reasoning,
                    overridden_by, user_id
                )).fetchone()
            return db.execute("""
                INSERT INTO score_overrides(
                    repository_id, session_id, criterion_key,
                    original_score, overridden_score, reasoning, overridden_by
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
            """, (
                repository_id, session_id, criterion_key,
                original_score, overridden_score, reasoning, overridden_by
            )).fetchone()

    def list_by_repository(self, repository_id, session_id):
        with connect() as db:
            return db.execute("""
                SELECT * FROM score_overrides
                WHERE repository_id=%s AND session_id=%s
                ORDER BY created_at DESC
            """, (repository_id, session_id)).fetchall()

    def get_latest(self, repository_id, session_id):
        with connect() as db:
            return db.execute("""
                SELECT * FROM score_overrides
                WHERE repository_id=%s AND session_id=%s
                ORDER BY created_at DESC LIMIT 1
            """, (repository_id, session_id)).fetchone()


class AuditLogRepository:
    def append(self, repository_id, session_id, action, old_value='',
               new_value='', reasoning='', performed_by='instructor', user_id=None):
        with connect() as db:
            if user_id:
                return db.execute("""
                    INSERT INTO audit_log(
                        repository_id, session_id, action,
                        old_value, new_value, reasoning,
                        performed_by, performed_by_user
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                """, (
                    repository_id, session_id, action,
                    old_value, new_value, reasoning,
                    performed_by, user_id
                )).fetchone()
            return db.execute("""
                INSERT INTO audit_log(
                    repository_id, session_id, action,
                    old_value, new_value, reasoning, performed_by
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
            """, (
                repository_id, session_id, action,
                old_value, new_value, reasoning, performed_by
            )).fetchone()

    def list_by_repository(self, repository_id, session_id):
        with connect() as db:
            return db.execute("""
                SELECT * FROM audit_log
                WHERE repository_id=%s AND session_id=%s
                ORDER BY created_at DESC
            """, (repository_id, session_id)).fetchall()

    def list_all(self, session_id=None, action=None, limit=50, offset=0):
        """Newest first, with who did it as a name rather than a user id; one extra row tells the caller there is more."""
        with connect() as db:
            q = """
                SELECT a.*, r.roll_number, r.repo_url, s.name AS session_name,
                       COALESCE(NULLIF(u.display_name, ''), u.email) AS performed_by_name
                FROM audit_log a
                JOIN repositories r ON r.id = a.repository_id
                JOIN evaluation_sessions s ON s.id = a.session_id
                LEFT JOIN users u ON u.id::text = a.performed_by
                WHERE 1=1
            """
            params = []
            if session_id:
                q += " AND a.session_id=%s"
                params.append(session_id)
            if action:
                q += " AND a.action=%s"
                params.append(action)
            q += " ORDER BY a.created_at DESC LIMIT %s OFFSET %s"
            params += [limit, offset]
            return db.execute(q, params).fetchall()

    def distinct_actions(self):
        with connect() as db:
            rows = db.execute("SELECT DISTINCT action FROM audit_log ORDER BY action").fetchall()
            return [r["action"] for r in rows]
