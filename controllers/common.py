import json
import uuid

from flask import abort, current_app, request
from flask_login import current_user


def services(): return current_app.extensions["services"]


# Endpoints reachable without signing in.
PUBLIC_ENDPOINTS = {"auth.login_page", "auth.login_api", "static"}


def enforce_access():
    """App-wide before_request guard, so new routes are protected by default.

    Every endpoint except the login page/API and static files needs a signed-in
    user, and any route with a <session_id> in its URL needs access to that
    session (creator, shared with the user, or admin).
    """
    if request.endpoint is None or request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if not current_user.is_authenticated:
        return current_app.login_manager.unauthorized()
    args = request.view_args or {}
    for key in ("session_id", "repository_id"):
        if key in args:
            try:
                uuid.UUID(str(args[key]))
            except ValueError:
                abort(404)
    session_id = args.get("session_id")
    if session_id:
        sessions = services().sessions
        if not sessions.can_access(session_id, current_user.id, current_user.is_admin()):
            abort(404 if sessions.get_session(session_id) is None else 403)
    return None


def parse_evaluation(payload):
    if isinstance(payload, str):
        try: payload = json.loads(payload)
        except (TypeError, json.JSONDecodeError): payload = {}
    final = (payload or {}).get("final", {}) or {}
    total = float(final.get("total_score") or final.get("total_out_of_80", 0) or 0)
    normalized = float(final.get("normalized_to_20", total / 4) or 0)
    label = mark_band(normalized)
    return total, round(normalized, 2), str(final.get("overall_remarks", "Evaluation completed.")), label


def mark_band(mark):
    """The band shown for an AI mark out of 20; None means there is no AI score."""
    if mark is None:
        return "No AI score"
    return "Strong" if mark >= 16 else "On track" if mark >= 12 else "Borderline" if mark >= 8 else "At risk"


def _batch_commit_counts(repository_ids):
    """Fetch commits_count from ingestion_records for a batch of repository IDs."""
    from database import connect
    ids = [str(rid) for rid in repository_ids if rid]
    if not ids:
        return {}
    try:
        with connect() as db:
            rows = db.execute("""
                SELECT DISTINCT ON (repository_id) repository_id,
                    snapshot->'github_metadata'->>'commits_count' AS commits_count
                FROM ingestion_records
                WHERE repository_id = ANY(%s)
                ORDER BY repository_id, created_at DESC
            """, [ids])
            return {str(r["repository_id"]): int(r["commits_count"]) for r in rows if r["commits_count"]}
    except Exception:
        return {}


def evaluation_of(row):
    return ((row.get("evaluation_data") or {}).get("evaluation")) or {}


def session_context(session_id):
    container = services(); session = container.sessions.get_session(session_id)
    if session:
        from services.assignment_settings import summary
        session = {**session, "setup": summary(session.get("settings") or {})}
    if not session: abort(404)
    if not container.sessions.can_access(session_id, current_user.id, current_user.is_admin()):
        abort(403)
    rows = []
    for repository in container.repositories.list_repositories(session_id):
        repo_data = repository["repo_data"]; evaluation = repository["evaluation_data"].get("evaluation", {})
        total, normalized, remarks, label = parse_evaluation(evaluation)
        is_public, has_readme = repo_data.get("public") is True, repo_data.get("readme_exists") is True
        status = repository["status"]
        if status == "Completed": status = label
        rows.append({**repository, "repo": repository["repo_url"], "score": total, "normalized": normalized,
            "remarks": remarks, "display_status": status, "commit_count": repo_data.get("commit_count", 0),
            "public": is_public, "readme": has_readme,
            "language": repo_data.get("language", ""),
            "description": repo_data.get("description", ""),
            "stars_count": repo_data.get("stars_count", 0),
            "forks_count": repo_data.get("forks_count", 0),
            "topics": repo_data.get("topics", []),
            "license_info": repo_data.get("license_info", ""),
            "open_issues_count": repo_data.get("open_issues_count", 0),
            "watchers_count": repo_data.get("watchers_count", 0),
            "size": repo_data.get("size", 0),
            "default_branch": repo_data.get("default_branch", ""),
            "progress": repository.get("progress_pct", 100 if repository["status"] == "Completed" else 50 if repository["status"] == "Evaluating" else 0),
            "current_step": repository.get("current_step", "")})
    ingestion_commits = _batch_commit_counts([r.get("id") for r in rows])
    for row in rows:
        rid = str(row.get("id", ""))
        if rid in ingestion_commits and ingestion_commits[rid] > (row.get("commit_count") or 0):
            row["commit_count"] = ingestion_commits[rid]
    # One source for each repository's mark and review state: the stored AI result and the review queue.
    states = container.repositories.repository.review_states(session_id)
    for row in rows:
        st = states.get(str(row.get("id", ""))) or {}
        mark = st.get("mark")
        row["normalized"] = mark  # None: no AI score (not evaluated yet, or an imported record)
        row["score"] = st.get("points")
        row["max_points"] = st.get("max_points")
        row["review_status"] = st.get("review_status")
        row["needs_review"] = st.get("review_status") in ("pending", "in_review")
        row["has_review"] = st.get("review_status") == "reviewed"
        row["rubric_mismatch"] = bool(st.get("rubric_mismatch"))
        row["unevaluated_count"] = int(st.get("unevaluated_count") or 0)
        row["low_confidence_count"] = int(st.get("low_confidence_count") or 0)
        row["has_low_confidence"] = row["low_confidence_count"] > 0 and row["needs_review"]
        row["assignment_checks"] = (evaluation_of(row) or {}).get("assignment_checks") or []
        if row["status"] == "Completed":
            row["display_status"] = mark_band(mark)
    # Fetch plagiarism data for the session
    plagiarism = []
    try:
        plagiarism = container.repositories.plagiarism(session_id) or []
    except Exception:
        pass
    completed = [row for row in rows if row["status"] == "Completed"]
    scored = [row["normalized"] for row in rows if row["normalized"] is not None]
    queued = [row for row in rows if row["review_status"]]
    pending = sum(row["status"] in {"Pending", "Failed"} for row in rows)
    awaiting = sum(row["needs_review"] for row in rows)
    return session, rows, {"total": len(rows), "completed": len(completed),
        "pending": pending, "failed": sum(row["status"] == "Failed" for row in rows),
        "awaiting_review": awaiting, "needs_action": pending + awaiting,
        "queued": len(queued), "reviewed": sum(row["has_review"] for row in rows),
        "scored": len(scored), "average": round(sum(scored) / len(scored), 1) if scored else None,
        "public": sum(row["public"] for row in completed), "readme": sum(row["readme"] for row in completed)}, plagiarism
