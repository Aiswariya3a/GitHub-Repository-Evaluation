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
                er.error evaluation_error,NULL error_details,er.assignment_checks
                FROM repositories r LEFT JOIN evaluation_results er ON er.repository_id=r.id
                WHERE r.session_id=%s ORDER BY r.created_at""", (session_id,)).fetchall()

    def get(self, session_id, repository_id):
        with connect() as db:
            return db.execute("""SELECT r.*,er.id evaluation_id,er.total_score,er.max_score,er.normalized_to_20,
                er.rubric_version_id evaluation_rubric_version_id,
                COALESCE(er.feedback->>'summary','') overall_remarks,
                er.error evaluation_error,NULL error_details,er.assignment_checks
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

    # Sessions the caller may see: admins see all, instructors their own and those shared with them.
    _ACCESS = """(%(admin)s OR s.created_by::text = %(uid)s OR EXISTS (
        SELECT 1 FROM session_shares sh WHERE sh.session_id = s.id AND sh.user_id::text = %(uid)s))"""
    # Rubric criteria with no entry in the result, plus entries saved as "not evaluated"
    # (their AI step failed; they are scored 0 toward the total).
    _UNEVALUATED = """((SELECT COUNT(*) FROM rubric_categories rcat JOIN rubric_criteria rc ON rc.category_id=rcat.id
        WHERE rcat.rubric_version_id=er.rubric_version_id AND NOT EXISTS (
            SELECT 1 FROM jsonb_array_elements(COALESCE(er.criterion_results,'[]'::jsonb)) c
            WHERE c->>'criterion_key'=rc.criterion_key AND c->>'category_code'=rcat.code))
        + (SELECT COUNT(*) FROM jsonb_array_elements(COALESCE(er.criterion_results,'[]'::jsonb)) c
           WHERE (c->>'not_evaluated')::boolean IS TRUE AND NOT COALESCE((c->>'overridden')::boolean,false)))"""
    # The result was scored with criteria that belong to none of its rubric version's categories.
    _RUBRIC_MISMATCH = """(jsonb_array_length(COALESCE(er.criterion_results,'[]'::jsonb))>0 AND NOT EXISTS (
        SELECT 1 FROM jsonb_array_elements(er.criterion_results) c
        JOIN rubric_categories rcat ON rcat.rubric_version_id=er.rubric_version_id AND rcat.code=c->>'category_code'
        JOIN rubric_criteria rc ON rc.category_id=rcat.id AND rc.criterion_key=c->>'criterion_key'))"""
    # The criterion an instructor should look at first: one that was not evaluated, else the
    # lowest AI confidence. Criteria already overridden by an instructor are skipped.
    _WEAKEST = """LEFT JOIN LATERAL (SELECT name, confidence, not_evaluated FROM (
            SELECT rc.name, NULL::numeric confidence, true not_evaluated, rcat.sort_order o1, rc.sort_order o2
            FROM rubric_categories rcat JOIN rubric_criteria rc ON rc.category_id=rcat.id
            WHERE rcat.rubric_version_id=er.rubric_version_id AND NOT EXISTS (
                SELECT 1 FROM jsonb_array_elements(COALESCE(er.criterion_results,'[]'::jsonb)) c
                WHERE c->>'criterion_key'=rc.criterion_key AND c->>'category_code'=rcat.code)
            UNION ALL
            SELECT COALESCE(rc.name, c->>'name', c->>'criterion_key'),
                CASE WHEN jsonb_typeof(c->'confidence')='number' THEN (c->>'confidence')::numeric END,
                COALESCE((c->>'not_evaluated')::boolean,false), COALESCE(rcat.sort_order,0), COALESCE(rc.sort_order,0)
            FROM jsonb_array_elements(COALESCE(er.criterion_results,'[]'::jsonb)) c
            LEFT JOIN rubric_categories rcat ON rcat.rubric_version_id=er.rubric_version_id AND rcat.code=c->>'category_code'
            LEFT JOIN rubric_criteria rc ON rc.category_id=rcat.id AND rc.criterion_key=c->>'criterion_key'
            WHERE NOT COALESCE((c->>'overridden')::boolean,false)
        ) x ORDER BY not_evaluated DESC, confidence ASC NULLS LAST, o1, o2 LIMIT 1) w ON true"""
    # Plagiarism pairs at or above this similarity are surfaced on the dashboard.
    SIMILARITY_ALERT = 0.8

    def review_states(self, session_id):
        """Per repository of a session: its AI mark, review state and scoring problems, keyed by id."""
        with connect() as db:
            rows = db.execute(f"""SELECT r.id::text id, er.normalized_to_20::float mark, er.total_score::float points,
                er.max_score::float max_points, rq.status review_status,
                (er.id IS NOT NULL AND {self._RUBRIC_MISMATCH}) rubric_mismatch,
                CASE WHEN er.id IS NULL THEN 0 ELSE {self._UNEVALUATED} END unevaluated_count,
                jsonb_array_length(COALESCE(er.low_confidence_criteria,'[]'::jsonb)) low_confidence_count
                FROM repositories r LEFT JOIN evaluation_results er ON er.repository_id=r.id
                LEFT JOIN review_queue rq ON rq.repository_id=r.id AND rq.session_id=r.session_id
                WHERE r.session_id=%s""", (session_id,)).fetchall()
        return {row["id"]: row for row in rows}

    def dashboard_metrics(self, user_id=None, is_admin=False):
        """Everything the dashboard shows, limited to sessions the caller can access."""
        p = {"uid": str(user_id) if user_id else None, "admin": bool(is_admin),
             "similarity": self.SIMILARITY_ALERT}
        access, weakest = self._ACCESS, self._WEAKEST
        unevaluated, mismatch = self._UNEVALUATED, self._RUBRIC_MISMATCH
        with connect() as db:
            metrics = db.execute(f"""SELECT COUNT(DISTINCT s.id) session_count,COUNT(r.id) repository_count,
                COUNT(r.id) FILTER(WHERE r.evaluation_status='Completed') evaluated_count,
                COUNT(r.id) FILTER(WHERE r.evaluation_status='Evaluating') running_count,
                COUNT(r.id) FILTER(WHERE r.evaluation_status='Failed') failed_count,
                COUNT(er.id) FILTER(WHERE er.normalized_to_20 IS NOT NULL) scored_count,
                COALESCE(AVG(er.normalized_to_20),0) average_health
                FROM evaluation_sessions s LEFT JOIN repositories r ON r.session_id=s.id
                LEFT JOIN evaluation_results er ON er.repository_id=r.id WHERE {access}""", p).fetchone()
            review_total = db.execute(f"""SELECT COUNT(*) count FROM review_queue rq
                JOIN evaluation_sessions s ON s.id=rq.session_id
                WHERE rq.status<>'reviewed' AND {access}""", p).fetchone()["count"]
            review_queue = db.execute(f"""SELECT r.id,r.session_id,r.roll_number,r.repo_url,s.name session_name,
                rq.status review_status,rq.flag_reason,er.normalized_to_20,
                w.name weakest_name,w.confidence weakest_confidence,w.not_evaluated weakest_not_evaluated,
                {mismatch} rubric_mismatch,
                jsonb_array_length(COALESCE(er.low_confidence_criteria,'[]'::jsonb)) low_confidence_count
                FROM review_queue rq JOIN repositories r ON r.id=rq.repository_id
                JOIN evaluation_sessions s ON s.id=rq.session_id
                LEFT JOIN evaluation_results er ON er.repository_id=r.id
                {weakest}
                WHERE rq.status<>'reviewed' AND {access}
                ORDER BY rubric_mismatch DESC NULLS LAST,w.not_evaluated DESC NULLS LAST,w.confidence ASC NULLS LAST,
                    er.normalized_to_20 ASC NULLS LAST LIMIT 6""", p).fetchall()
            # Repositories needing attention for reasons other than the review queue (shown there already).
            attention_where = f"""{access} AND NOT EXISTS (SELECT 1 FROM review_queue q
                    WHERE q.repository_id=r.id AND q.status<>'reviewed')
                AND (r.evaluation_status IN ('Failed','Evaluating') OR (er.id IS NOT NULL AND ({mismatch} OR {unevaluated}>0)))"""
            attention_total = db.execute(f"""SELECT COUNT(*) count FROM repositories r
                JOIN evaluation_sessions s ON s.id=r.session_id LEFT JOIN evaluation_results er ON er.repository_id=r.id
                WHERE {attention_where}""", p).fetchone()["count"]
            attention = db.execute(f"""SELECT r.id,r.session_id,r.roll_number,r.repo_url,r.evaluation_status,r.error,
                r.progress_pct,r.updated_at,s.name session_name,er.normalized_to_20,
                COALESCE({mismatch},false) rubric_mismatch,COALESCE({unevaluated},0) unevaluated_count
                FROM repositories r JOIN evaluation_sessions s ON s.id=r.session_id
                LEFT JOIN evaluation_results er ON er.repository_id=r.id
                WHERE {attention_where}
                ORDER BY (r.evaluation_status='Failed') DESC,(r.evaluation_status='Evaluating') DESC,
                    rubric_mismatch DESC,unevaluated_count DESC,r.updated_at DESC LIMIT 6""", p).fetchall()
            running = db.execute(f"""SELECT r.id,r.session_id,r.roll_number,r.repo_url,r.updated_at,s.name session_name
                FROM repositories r JOIN evaluation_sessions s ON s.id=r.session_id
                WHERE r.evaluation_status='Evaluating' AND {access} ORDER BY r.updated_at""", p).fetchall()
            score_distribution = db.execute(f"""SELECT
                COUNT(er.id) FILTER(WHERE er.normalized_to_20<8) low,
                COUNT(er.id) FILTER(WHERE er.normalized_to_20>=8 AND er.normalized_to_20<12) review,
                COUNT(er.id) FILTER(WHERE er.normalized_to_20>=12 AND er.normalized_to_20<16) track,
                COUNT(er.id) FILTER(WHERE er.normalized_to_20>=16) strong,
                COUNT(r.id) FILTER(WHERE r.evaluation_status='Completed' AND er.normalized_to_20 IS NULL) unscored
                FROM repositories r JOIN evaluation_sessions s ON s.id=r.session_id
                LEFT JOIN evaluation_results er ON er.repository_id=r.id WHERE {access}""", p).fetchone()
            similarity_total = db.execute(f"""SELECT COUNT(*) count FROM plagiarism_results pr
                JOIN evaluation_sessions s ON s.id=pr.session_id
                WHERE pr.similarity>=%(similarity)s AND {access}""", p).fetchone()["count"]
            similarity_alerts = db.execute(f"""SELECT pr.session_id,s.name session_name,pr.roll1,pr.roll2,pr.similarity
                FROM plagiarism_results pr JOIN evaluation_sessions s ON s.id=pr.session_id
                WHERE pr.similarity>=%(similarity)s AND {access}
                ORDER BY pr.similarity DESC LIMIT 5""", p).fetchall()
            sessions = db.execute(f"""SELECT s.id,s.name,s.status,s.updated_at,rb.name rubric_name,
                COUNT(DISTINCT r.id) repository_count,
                COUNT(DISTINCT r.id) FILTER(WHERE r.evaluation_status='Completed') evaluated_count,
                COUNT(DISTINCT r.id) FILTER(WHERE r.evaluation_status='Evaluating') running_count,
                COUNT(DISTINCT rq.id) FILTER(WHERE rq.status<>'reviewed') awaiting_review
                FROM evaluation_sessions s
                LEFT JOIN rubric_versions rv ON rv.id=s.rubric_version_id
                LEFT JOIN rubrics rb ON rb.id=rv.rubric_id
                LEFT JOIN repositories r ON r.session_id=s.id
                LEFT JOIN review_queue rq ON rq.repository_id=r.id
                WHERE {access} GROUP BY s.id,rb.name ORDER BY s.updated_at DESC LIMIT 5""", p).fetchall()
        return {"metrics": metrics, "review_total": review_total, "review_queue": review_queue,
                "attention_total": attention_total, "attention": attention, "running_evaluations": running,
                "score_distribution": score_distribution, "similarity_total": similarity_total,
                "similarity_alerts": similarity_alerts, "similarity_threshold": self.SIMILARITY_ALERT,
                "sessions": sessions}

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
            repositories = db.execute(f"""SELECT r.id,r.session_id,r.roll_number label,r.repo_url hint,s.name session_name
                FROM repositories r JOIN evaluation_sessions s ON s.id = r.session_id
                WHERE (r.roll_number ILIKE %(pattern)s OR r.repo_url ILIKE %(pattern)s) AND {access}
                ORDER BY r.updated_at DESC LIMIT 8""", params).fetchall()
        return sessions, repositories
