from database import connect


class UserRepository:
    def create(self, email, password_hash, display_name, department,
               role_id, is_active=True, force_password_change=True):
        with connect() as db:
            return db.execute("""
                INSERT INTO users (email, password_hash, display_name, department,
                                   role_id, is_active, force_password_change)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
            """, (email, password_hash, display_name, department,
                  role_id, is_active, force_password_change)).fetchone()

    def get_by_email(self, email):
        with connect() as db:
            return db.execute("SELECT * FROM users WHERE email=%s",
                             (email,)).fetchone()

    def get_by_id(self, user_id):
        with connect() as db:
            return db.execute("SELECT * FROM users WHERE id=%s",
                             (user_id,)).fetchone()

    def get_by_id_with_role(self, user_id):
        with connect() as db:
            return db.execute("""
                SELECT u.*, r.name AS role_name
                FROM users u
                JOIN roles r ON r.id = u.role_id
                WHERE u.id=%s
            """, (user_id,)).fetchone()

    def set_password(self, user_id, new_password_hash):
        with connect() as db:
            return db.execute("""
                UPDATE users SET password_hash=%s, updated_at=now()
                WHERE id=%s
            """, (new_password_hash, user_id))

    def clear_password_change_flag(self, user_id):
        with connect() as db:
            return db.execute("""
                UPDATE users SET force_password_change=FALSE, updated_at=now()
                WHERE id=%s
            """, (user_id,))

    def set_active(self, user_id, is_active):
        with connect() as db:
            return db.execute("""
                UPDATE users SET is_active=%s, updated_at=now()
                WHERE id=%s
            """, (is_active, user_id))

    def list_users(self):
        with connect() as db:
            return db.execute("""
                SELECT u.*, r.name AS role_name
                FROM users u
                JOIN roles r ON r.id = u.role_id
                ORDER BY u.created_at DESC
            """).fetchall()

    def count_users(self):
        with connect() as db:
            row = db.execute("SELECT COUNT(*) AS count FROM users").fetchone()
            return row["count"]

    def backfill_session_ownership(self, user_id):
        with connect() as db:
            return db.execute("""
                UPDATE evaluation_sessions
                SET created_by=%s
                WHERE created_by IS NULL
            """, (user_id,))

    def backfill_hitl_performed_by(self, user_id):
        with connect() as db:
            audit_rows = db.execute("""
                UPDATE audit_log SET performed_by_user=%s
                WHERE performed_by_user IS NULL
            """, (user_id,)).rowcount
            score_rows = db.execute("""
                UPDATE score_overrides SET overridden_by_user=%s
                WHERE overridden_by_user IS NULL
            """, (user_id,)).rowcount
            review_rows = db.execute("""
                UPDATE review_queue SET assigned_reviewer_user=%s
                WHERE assigned_reviewer_user IS NULL
            """, (user_id,)).rowcount
            return {
                "audit_log": audit_rows,
                "score_overrides": score_rows,
                "review_queue": review_rows,
            }

    def create_instructor(self, email, password_hash, display_name, department):
        with connect() as db:
            role = db.execute("SELECT id FROM roles WHERE name='instructor'").fetchone()
            if not role:
                raise RuntimeError("Instructor role not found")
            return self.create(email, password_hash, display_name, department, role["id"])

    def get_role_by_name(self, name):
        with connect() as db:
            return db.execute("SELECT * FROM roles WHERE name=%s",
                             (name,)).fetchone()
