from psycopg.types.json import Jsonb

from database import connect


class RepositoryRepository:
    def add(self, session_id, roll_number, repo_url):
        with connect() as db:
            return db.execute("""INSERT INTO repositories(session_id,roll_number,repo_url)
                VALUES (%s,%s,%s) ON CONFLICT(session_id,repo_url) DO NOTHING RETURNING id""",
                (session_id, roll_number, repo_url)).fetchone()

    def list(self, session_id):
        with connect() as db:
            return db.execute("""SELECT r.*,er.id evaluation_id,er.total_score,er.max_score,er.normalized_to_20,
                er.rubric_version_id evaluation_rubric_version_id,
                COALESCE(er.feedback->>'summary','') overall_remarks,
                er.error evaluation_error,NULL error_details
                FROM repositories r LEFT JOIN evaluation_results er ON er.repository_id=r.id
                WHERE r.session_id=%s ORDER BY r.created_at""", (session_id,)).fetchall()

    def get(self, session_id, repository_id):
        with connect() as db:
            return db.execute("""SELECT r.*,er.id evaluation_id,er.total_score,er.max_score,er.normalized_to_20,
                er.rubric_version_id evaluation_rubric_version_id,
                COALESCE(er.feedback->>'summary','') overall_remarks,
                er.error evaluation_error,NULL error_details
                FROM repositories r LEFT JOIN evaluation_results er ON er.repository_id=r.id
                WHERE r.session_id=%s AND r.id=%s""", (session_id, repository_id)).fetchone()

    def queue(self, session_id, repository_id):
        with connect() as db:
            return bool(db.execute("""UPDATE repositories SET evaluation_status='Pending',error='',updated_at=now()
                WHERE id=%s AND session_id=%s""", (repository_id, session_id)).rowcount)

    def mark_running(self, repository_ids):
        with connect() as db:
            db.execute("UPDATE repositories SET evaluation_status='Evaluating',error='',progress_pct=5,current_step='Queued',updated_at=now() WHERE id=ANY(%s)", (repository_ids,))

    def update_progress(self, repository_id, pct, step):
        with connect() as db:
            db.execute("UPDATE repositories SET progress_pct=%s,current_step=%s,updated_at=now() WHERE id=%s AND evaluation_status='Evaluating'", (pct, step, repository_id))

    def mark_failed(self, repository_ids, error):
        with connect() as db:
            db.execute("""UPDATE repositories SET evaluation_status='Failed',error=%s,updated_at=now()
                WHERE id=ANY(%s) AND evaluation_status='Evaluating'""", (error, repository_ids))

    def recover_interrupted(self):
        with connect() as db:
            return db.execute("""UPDATE repositories SET evaluation_status='Pending',
                error='Previous evaluation was interrupted; ready to retry.',updated_at=now()
                WHERE evaluation_status='Evaluating'""").rowcount

    def save_analysis(self, repository_id, repo_data):
        with connect() as db:
            db.execute("""UPDATE repositories SET is_public=%s,readme_exists=%s,commit_count=%s,
                evaluation_status='Completed',error='',evaluated_at=now(),updated_at=now() WHERE id=%s""",
                (repo_data.get("public"), repo_data.get("readme_exists"), repo_data.get("commit_count"), repository_id))

    def dashboard_metrics(self):
        with connect() as db:
            metrics = db.execute("""SELECT COUNT(DISTINCT s.id) session_count,COUNT(r.id) repository_count,
                COUNT(r.id) FILTER(WHERE r.evaluation_status='Completed') evaluated_count,
                COUNT(r.id) FILTER(WHERE r.evaluation_status='Evaluating') running_count,
                COALESCE(AVG(er.normalized_to_20),0) average_health
                FROM evaluation_sessions s LEFT JOIN repositories r ON r.session_id=s.id
                LEFT JOIN evaluation_results er ON er.repository_id=r.id""").fetchone()
            recent = db.execute("""SELECT r.id,r.session_id,r.roll_number,r.repo_url,r.evaluation_status,
                r.updated_at,s.name session_name,er.normalized_to_20
                FROM repositories r JOIN evaluation_sessions s ON s.id=r.session_id
                LEFT JOIN evaluation_results er ON er.repository_id=r.id ORDER BY r.updated_at DESC LIMIT 8""").fetchall()
            running = db.execute("""SELECT r.id,r.session_id,r.roll_number,r.repo_url,r.updated_at,s.name session_name
                FROM repositories r JOIN evaluation_sessions s ON s.id=r.session_id
                WHERE r.evaluation_status='Evaluating' ORDER BY r.updated_at""").fetchall()
            leaderboard = db.execute("""SELECT r.id,r.session_id,r.roll_number,r.repo_url,er.normalized_to_20,
                COALESCE(er.feedback->>'summary','') overall_remarks,s.name session_name
                FROM repositories r JOIN evaluation_results er ON er.repository_id=r.id
                JOIN evaluation_sessions s ON s.id=r.session_id WHERE r.evaluation_status='Completed'
                ORDER BY er.normalized_to_20 DESC NULLS LAST LIMIT 8""").fetchall()
            score_distribution = db.execute("""SELECT
                COUNT(*) FILTER(WHERE normalized_to_20<8) low,
                COUNT(*) FILTER(WHERE normalized_to_20>=8 AND normalized_to_20<12) review,
                COUNT(*) FILTER(WHERE normalized_to_20>=12 AND normalized_to_20<16) track,
                COUNT(*) FILTER(WHERE normalized_to_20>=16) strong FROM evaluation_results""").fetchone()
            technologies = db.execute("""SELECT name,COUNT(*) count FROM technologies GROUP BY name
                ORDER BY count DESC,name LIMIT 10""").fetchall()
        return metrics, recent, running, leaderboard, score_distribution, technologies

    def related_data(self, repository_id):
        tables = ("code_quality", "documentation", "collaboration", "project_health", "technologies",
                  "contributors", "commits", "pull_requests", "issues", "files")
        with connect() as db:
            return {table: db.execute(f"SELECT * FROM {table} WHERE repository_id=%s ORDER BY created_at DESC", (repository_id,)).fetchall() for table in tables}

    def technologies_for_session(self, session_id):
        with connect() as db:
            return db.execute("""SELECT t.name,COUNT(*) count FROM technologies t
                JOIN repositories r ON r.id=t.repository_id WHERE r.session_id=%s
                GROUP BY t.name ORDER BY count DESC,t.name""", (session_id,)).fetchall()

    def update_github_metadata(self, repository_id: str, meta: dict):
        with connect() as db:
            db.execute("""UPDATE repositories SET
                description=%s, language=%s, topics=%s,
                stars_count=%s, forks_count=%s, size=%s,
                default_branch=%s, license_info=%s,
                open_issues_count=%s, watchers_count=%s,
                github_created_at=%s, github_updated_at=%s,
                is_public=%s, updated_at=now()
                WHERE id=%s""", (
                meta.get("description", ""),
                meta.get("language", ""),
                Jsonb(meta.get("topics", [])),
                meta.get("stars_count", 0),
                meta.get("forks_count", 0),
                meta.get("size", 0),
                meta.get("default_branch", ""),
                meta.get("license_info", ""),
                meta.get("open_issues_count", 0),
                meta.get("watchers_count", 0),
                meta.get("github_created_at") or None,
                meta.get("github_updated_at") or None,
                meta.get("is_public", False),
                repository_id,
            ))

    def delete(self, session_id, repository_id):
        with connect() as db:
            return bool(db.execute("DELETE FROM repositories WHERE id=%s AND session_id=%s", (repository_id, session_id)).rowcount)

    def search(self, query, user_id=None, is_admin=False):
        """Search sessions and repositories the user can access (all of them for admins)."""
        params = {"pattern": f"%{query}%", "uid": user_id, "admin": bool(is_admin)}
        access = """(%(admin)s OR s.created_by::text = %(uid)s OR EXISTS (
            SELECT 1 FROM session_shares sh WHERE sh.session_id = s.id AND sh.user_id::text = %(uid)s))"""
        with connect() as db:
            sessions = db.execute(f"""SELECT s.id,s.name label,s.status hint FROM evaluation_sessions s
                WHERE (s.name ILIKE %(pattern)s OR s.description ILIKE %(pattern)s) AND {access}
                ORDER BY s.updated_at DESC LIMIT 6""", params).fetchall()
            repositories = db.execute(f"""SELECT r.id,r.session_id,r.roll_number label,r.repo_url hint
                FROM repositories r JOIN evaluation_sessions s ON s.id = r.session_id
                WHERE (r.roll_number ILIKE %(pattern)s OR r.repo_url ILIKE %(pattern)s) AND {access}
                ORDER BY r.updated_at DESC LIMIT 8""", params).fetchall()
        return sessions, repositories
