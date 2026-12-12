from flask import Blueprint, abort, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import login_required, current_user

from services.session_service import VALID_STATUSES
from .common import services, session_context

session_controller = Blueprint("session", __name__)

@session_controller.get("/")
@login_required
def dashboard(): return render_template("overview.html", title="Home")

@session_controller.get("/sessions")
@login_required
def sessions_page(): return render_template("dashboard.html", title="Sessions")

@session_controller.get("/reports")
@login_required
def reports_page():
    # Reports are downloaded from each session now; keep old links working.
    return redirect(url_for("session.sessions_page"))

@session_controller.get("/help")
@login_required
def help_page(): return render_template("help.html", title="Help")

@session_controller.get("/reviews")
@login_required
def reviews_page(): return render_template("reviews.html", title="Reviews")

@session_controller.get("/audit")
@login_required
def audit_page():
    if not current_user.is_admin(): abort(403)
    actions = services().reviews.get_distinct_actions()
    sessions_list = services().sessions.list_sessions()
    return render_template("audit.html", title="Audit log", actions=actions, sessions=sessions_list)

@session_controller.get("/analytics")
@login_required
def analytics_page():
    # The class overview lives on Home now.
    return redirect(url_for("session.dashboard"))

@session_controller.get("/settings")
@login_required
def settings_page(): return render_template("settings.html", title="Users & settings" if current_user.is_admin() else "My account")

@session_controller.get("/sessions/<session_id>")
@login_required
def detail(session_id):
    session, repositories, summary, plagiarism = session_context(session_id)
    return render_template("session.html", title=session["name"], session=session, repositories=repositories, summary=summary, plagiarism=plagiarism)

@session_controller.get("/sessions/<session_id>/marks.xlsx")
@login_required
def marks_sheet(session_id):
    """Roll number, mark and status for every repository: the sheet an instructor hands in."""
    session = services().sessions.get_session(session_id)
    if not session: abort(404)
    from services.marks_export import marks_workbook
    name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in session["name"]).strip("-")[:60] or "session"
    return send_file(marks_workbook(session_id), as_attachment=True, download_name=f"{name}-marks.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@session_controller.get("/api/sessions")
@login_required
def list_api():
    if current_user.is_admin():
        sessions = services().sessions.list_sessions()
    else:
        sessions = services().sessions.list_sessions(current_user.id, False)
    return jsonify(sessions)

@session_controller.post("/api/sessions")
@login_required
def create_api():
    payload = request.get_json(silent=True) or {}
    try: return jsonify(services().sessions.create_session(payload.get("name", ""), payload.get("description", ""), payload.get("rubric_version_id"),
                                                       created_by=current_user.id, settings=payload.get("settings"))), 201
    except ValueError as exc: return jsonify(error=str(exc)), 400

@session_controller.put("/api/sessions/<session_id>/settings")
@login_required
def settings_api(session_id):
    """Replace the assignment setup. Repositories already evaluated keep their marks until re-evaluated."""
    try:
        if not services().sessions.update_settings(session_id, request.get_json(silent=True) or {}):
            return jsonify(error="Session not found."), 404
    except ValueError as exc: return jsonify(error=str(exc)), 400
    return jsonify(services().sessions.get_session(session_id))

@session_controller.get("/api/sessions/<session_id>")
@login_required
def detail_api(session_id):
    session, repositories, summary, plagiarism = session_context(session_id)
    return jsonify(session=session, repositories=repositories, summary=summary,
                   plagiarism=plagiarism, insights=services().repositories.session_insights(session_id))

@session_controller.get("/api/dashboard")
@login_required
def dashboard_api():
    data = services().repositories.dashboard(current_user.id, current_user.is_admin())
    # One definition of "awaiting review" everywhere: a queue entry not yet marked reviewed.
    data["pending_reviews"] = data["review_total"]
    return jsonify(data)

@session_controller.get("/api/system/model")
@login_required
def model_status_api():
    """Whether the local model server is reachable and has the models evaluations need."""
    from services.ollama_client import OllamaClient
    client = OllamaClient()
    models = [client.code_model, client.reasoning_model]
    try:
        client.validate_connectivity()
        return jsonify(ready=True, models=models, message="")
    except Exception as exc:
        return jsonify(ready=False, models=models, message=str(exc).splitlines()[0])

@session_controller.get("/api/audit")
@login_required
def audit_api():
    if not current_user.is_admin(): return jsonify(error="Admin access required."), 403
    session_id = request.args.get("session_id")
    action = request.args.get("action")
    page_size = 50
    offset = max(0, request.args.get("offset", 0, type=int))
    logs = services().reviews.get_all_audit_logs(session_id, action, page_size + 1, offset)
    return jsonify(logs=logs[:page_size], more=len(logs) > page_size, offset=offset)

@session_controller.get("/api/system/status")
@login_required
def system_status_api():
    import platform, sys
    from datetime import datetime
    from database.postgres import connect
    stats = {}
    try:
        with connect() as db:
            rows = db.execute("""
                SELECT relname AS table_name, n_live_tup AS row_estimate
                FROM pg_stat_user_tables ORDER BY relname
            """).fetchall()
            stats["tables"] = {r["table_name"]: r["row_estimate"] for r in rows}
            exact = {}
            for tbl in ["evaluation_sessions","repositories","evaluation_results","ingestion_records","rubrics","rubric_versions","plagiarism_results"]:
                r = db.execute(f"SELECT COUNT(*) c FROM {tbl}").fetchone()
                exact[tbl] = r["c"]
            stats["table_counts"] = exact
        stats["database"] = "connected"
    except Exception as exc:
        stats["database"] = f"error: {exc}"
    ollama_config = {}
    try:
        svc = services()
        if hasattr(svc.evaluations, 'orchestrator'):
            o = svc.evaluations.orchestrator.ollama
            if o:
                ollama_config = {
                    "host": o.base_url,
                    "timeout": o.timeout,
                    "code_model": o._model_map.get("code", ""),
                    "reasoning_model": o._model_map.get("reasoning", ""),
                }
    except Exception:
        pass
    return jsonify({
        "database": stats,
        "ollama": ollama_config,
        "system": {
            "python_version": sys.version.split()[0],
            "platform": platform.platform(),
            "hostname": platform.node(),
            "server_time": datetime.now().isoformat(),
        },
        "worker": {
            "type": "pipeline (async per-repo)",
            "mode": "in_process",
        },
    })

@session_controller.patch("/api/sessions/<session_id>")
@login_required
def update_api(session_id):
    payload = request.get_json(silent=True) or {}
    try:
        if not services().sessions.set_status(session_id, payload.get("status", "")): return jsonify(error="Session not found."), 404
        return jsonify(services().sessions.get_session(session_id))
    except ValueError as exc: return jsonify(error=str(exc), allowed_statuses=sorted(VALID_STATUSES)), 400

@session_controller.delete("/api/sessions/<session_id>")
@login_required
def delete_api(session_id):
    return ("", 204) if services().sessions.delete_session(session_id) else (jsonify(error="Session not found."), 404)

# ── Admin User Management Endpoints ───────────────────────────────────

@session_controller.get("/api/admin/users")
@login_required
def admin_list_users():
    if not current_user.is_admin():
        return jsonify(error="Admin access required."), 403
    users = services().auth.admin_list_users(current_user)
    return jsonify(users=users)

@session_controller.post("/api/admin/users")
@login_required
def admin_create_user():
    if not current_user.is_admin():
        return jsonify(error="Admin access required."), 403
    body = request.get_json(silent=True) or {}
    email = body.get("email", "").strip().lower()
    display_name = body.get("display_name", "").strip()
    department = body.get("department", "").strip()
    if not email or not display_name:
        return jsonify(error="Email and display name are required."), 400
    success, result = services().auth.admin_create_instructor(current_user, email, display_name, department)
    if not success:
        return jsonify(error=result), 400
    return jsonify(email=email, display_name=display_name, temporary_password=result)

@session_controller.post("/api/admin/users/<user_id>/toggle-active")
@login_required
def admin_toggle_active(user_id):
    if not current_user.is_admin():
        return jsonify(error="Admin access required."), 403
    success, msg = services().auth.admin_toggle_active(current_user, user_id)
    if not success:
        return jsonify(error=msg), 400
    return jsonify(message=msg)

@session_controller.post("/api/admin/users/<user_id>/reset-password")
@login_required
def admin_reset_user_password(user_id):
    if not current_user.is_admin():
        return jsonify(error="Admin access required."), 403
    success, result = services().auth.admin_reset_password(current_user, user_id)
    if not success:
        return jsonify(error=result), 400
    return jsonify(temporary_password=result)

class SessionController:
    blueprint = session_controller
