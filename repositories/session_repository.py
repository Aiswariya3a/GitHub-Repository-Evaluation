from database import connect
from psycopg.types.json import Jsonb


class SessionRepository:
    def create(self, name, description, rubric_version_id, created_by=None, settings=None):
        with connect() as db:
            return db.execute("INSERT INTO evaluation_sessions(name,description,rubric_version_id,created_by,settings) VALUES (%s,%s,%s,%s,%s) RETURNING *",
                              (name, description, rubric_version_id, created_by, Jsonb(settings or {}))).fetchone()

    def update_settings(self, session_id, settings):
        with connect() as db:
            return bool(db.execute("UPDATE evaluation_sessions SET settings=%s,updated_at=now() WHERE id=%s",
                                   (Jsonb(settings), session_id)).rowcount)

    # Review backlog and class average (AI-scored repositories only) shown on session cards.
    _SESSION_EXTRA = """(SELECT COUNT(*) FROM review_queue q WHERE q.session_id=s.id AND q.status<>'reviewed') awaiting_review,
                (SELECT COUNT(er.id) FROM evaluation_results er JOIN repositories sr ON sr.id=er.repository_id
                    WHERE sr.session_id=s.id AND er.normalized_to_20 IS NOT NULL) scored_count,
                (SELECT ROUND(AVG(er.normalized_to_20)::numeric,1) FROM evaluation_results er JOIN repositories sr ON sr.id=er.repository_id
                    WHERE sr.session_id=s.id AND er.normalized_to_20 IS NOT NULL)::float average_mark,"""

    def list(self):
        with connect() as db:
            return db.execute(f"""SELECT s.*,rb.name rubric_name,rb.rubric_type,rv.version rubric_version,
                {self._SESSION_EXTRA}
                COUNT(r.id) repository_count,COUNT(r.id) FILTER (WHERE r.evaluation_status='Completed') evaluated_count
                FROM evaluation_sessions s
                LEFT JOIN rubric_versions rv ON rv.id=s.rubric_version_id
                LEFT JOIN rubrics rb ON rb.id=rv.rubric_id
                LEFT JOIN repositories r ON r.session_id=s.id
                GROUP BY s.id,rb.name,rb.rubric_type,rv.version ORDER BY s.created_at DESC""").fetchall()

    def get(self, session_id):
        with connect() as db:
            return db.execute("""SELECT s.*,rb.name rubric_name,rb.rubric_type,rv.version rubric_version
                FROM evaluation_sessions s LEFT JOIN rubric_versions rv ON rv.id=s.rubric_version_id
                LEFT JOIN rubrics rb ON rb.id=rv.rubric_id WHERE s.id=%s""", (session_id,)).fetchone()

    def update_status(self, session_id, status):
        with connect() as db:
            return bool(db.execute("UPDATE evaluation_sessions SET status=%s,updated_at=now() WHERE id=%s", (status, session_id)).rowcount)

    def touch(self, session_id):
        with connect() as db:
            db.execute("UPDATE evaluation_sessions SET updated_at=now() WHERE id=%s", (session_id,))

    def list_by_user(self, user_id, is_admin=False):
        """List sessions accessible to a user. Admin sees all. Instructor sees own + shared."""
        if is_admin:
            return self.list()
        with connect() as db:
            return db.execute(f"""
                SELECT s.*, rb.name rubric_name, rb.rubric_type, rv.version rubric_version,
                    {self._SESSION_EXTRA}
                    COUNT(DISTINCT r.id) repository_count,
                    COUNT(DISTINCT r.id) FILTER (WHERE r.evaluation_status='Completed') evaluated_count
                FROM evaluation_sessions s
                LEFT JOIN rubric_versions rv ON rv.id=s.rubric_version_id
                LEFT JOIN rubrics rb ON rb.id=rv.rubric_id
                LEFT JOIN repositories r ON r.session_id=s.id
                LEFT JOIN session_shares sh ON sh.session_id=s.id AND sh.user_id=%s
                WHERE s.created_by=%s OR sh.user_id=%s
                GROUP BY s.id, rb.name, rb.rubric_type, rv.version
                ORDER BY s.created_at DESC
            """, (user_id, user_id, user_id)).fetchall()

    def user_can_access_session(self, session_id, user_id, is_admin=False):
        """Check if user can access a specific session."""
        if is_admin:
            return True
        with connect() as db:
            row = db.execute("""
                SELECT 1 FROM evaluation_sessions s
                LEFT JOIN session_shares sh ON sh.session_id=s.id AND sh.user_id=%s
                WHERE s.id=%s AND (s.created_by=%s OR sh.user_id=%s)
                LIMIT 1
            """, (user_id, session_id, user_id, user_id)).fetchone()
            return row is not None

    def delete(self, session_id):
        with connect() as db:
            return bool(db.execute("DELETE FROM evaluation_sessions WHERE id=%s", (session_id,)).rowcount)
