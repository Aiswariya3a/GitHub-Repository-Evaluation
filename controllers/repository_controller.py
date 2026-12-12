from flask import Blueprint, Response, abort, jsonify, render_template, request

from flask_login import current_user

from services.repository_import import normalize_github_url, parse_upload, template_bytes

from .common import services

repository_controller = Blueprint("repository", __name__)

@repository_controller.get("/api/search")
def search_api():
    query = request.args.get("q", "").strip()
    return jsonify(results=services().repositories.search(query, current_user.id, current_user.is_admin()))

@repository_controller.get("/sessions/<session_id>/repositories/<repository_id>")
def detail(session_id, repository_id):
    repository = services().repositories.get_repository(session_id, repository_id)
    if not repository: abort(404)
    return render_template("repository_detail.html", title=repository["roll_number"], session_id=session_id, repository_id=repository_id)

@repository_controller.get("/api/sessions/<session_id>/repositories/<repository_id>")
def detail_api(session_id, repository_id):
    repository = services().repositories.repository_detail(session_id, repository_id)
    return jsonify(repository=repository) if repository else (jsonify(error="Repository not found."), 404)

@repository_controller.post("/api/sessions/<session_id>/repositories")
def add_api(session_id):
    items = (request.get_json(silent=True) or {}).get("repositories", [])
    entries = []
    for index, item in enumerate(items):
        raw = str(item.get("repo_url", "")).strip()
        if not raw: continue
        url = normalize_github_url(raw)
        if not url:
            return jsonify(error=f"“{raw}” is not a GitHub repository URL. Use https://github.com/owner/repository."), 400
        entries.append({"repo": url, "roll": str(item.get("roll_number") or f"student-{index+1}").strip()})
    if not entries: return jsonify(error="Add at least one GitHub repository URL."), 400
    try: return jsonify(repositories=services().repositories.add_repositories(session_id, entries)), 201
    except LookupError as exc: return jsonify(error=str(exc)), 404
    except ValueError as exc: return jsonify(error=str(exc)), 409

@repository_controller.get("/api/repositories/import-template.xlsx")
def import_template():
    return Response(template_bytes(), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="repositories-template.xlsx"'})

@repository_controller.post("/api/sessions/<session_id>/repositories/import-preview")
def import_preview(session_id):
    """Check an uploaded sheet without adding anything; the page then adds the rows that passed."""
    upload = request.files.get("file")
    if not upload or not upload.filename: return jsonify(error="Choose a file to upload."), 400
    session = services().sessions.get_session(session_id)
    if not session: return jsonify(error="Session not found."), 404
    if session.get("status") != "Active": return jsonify(error="Repositories can only be added to an active session."), 409
    existing = services().repositories.repository.list(session_id)
    try: rows = parse_upload(upload.filename, upload.read(), existing)
    except ValueError as exc: return jsonify(error=str(exc)), 400
    ready = sum(1 for r in rows if not r["error"])
    return jsonify(rows=rows, ready=ready, problems=len(rows) - ready)

@repository_controller.delete("/api/sessions/<session_id>/repositories/<repository_id>")
def delete_api(session_id, repository_id):
    return ("", 204) if services().repositories.delete_repository(session_id, repository_id) else (jsonify(error="Repository not found."), 404)

class RepositoryController:
    blueprint = repository_controller
