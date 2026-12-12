import shutil

from flask import Blueprint, abort, flash, redirect, send_file, url_for

from .common import services

report_controller = Blueprint("report", __name__)

def send_generated(temp, path, name):
    response = send_file(path, as_attachment=True, download_name=name)
    response.call_on_close(lambda: shutil.rmtree(temp.name, ignore_errors=True))
    return response

def _filename(text):
    return "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(text)).strip("-")[:60] or "report"

@report_controller.get("/sessions/<session_id>/report")
def session_report(session_id):
    session = services().sessions.get_session(session_id)
    if not session: abort(404)
    try:
        temp, path = services().reports.generate(session_id)
        return send_generated(temp, path, f"{_filename(session['name'])}-report.pdf")
    except Exception as exc:
        flash(str(exc)); return redirect(url_for("session.detail", session_id=session_id))

@report_controller.get("/sessions/<session_id>/repositories/<repository_id>/report")
def repository_report(session_id, repository_id):
    session = services().sessions.get_session(session_id)
    repository = services().repositories.get_repository(session_id, repository_id) if session else None
    if not repository: abort(404)
    try:
        temp, path = services().reports.generate_repository(session_id, repository_id)
        return send_generated(temp, path, f"{_filename(session['name'])}-{_filename(repository['roll_number'])}.pdf")
    except Exception as exc:
        flash(str(exc)); return redirect(url_for("repository.detail", session_id=session_id, repository_id=repository_id))

class ReportController:
    blueprint = report_controller
