import os
from pathlib import Path

from asgiref.wsgi import WsgiToAsgi
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

load_dotenv()

from controllers import (AuthController, EvaluationController, ReportController,
                         RepositoryController, RubricController, SessionController, ReviewController)
from controllers.common import enforce_access
from services.container import ServiceContainer


ROOT = Path(__file__).resolve().parent
# All HTTP routes are registered through controller blueprints; touching this
# factory also guarantees Flask reloads versioned rubric and dashboard changes.


def create_app(service_container=None):
    app = Flask(__name__)
    # Set FLASK_SECRET_KEY in .env so logins survive restarts; random otherwise.
    app.secret_key = os.getenv("FLASK_SECRET_KEY", os.urandom(24).hex())
    app.extensions["services"] = service_container or ServiceContainer.build(ROOT)
    app.register_blueprint(SessionController.blueprint)
    app.register_blueprint(RepositoryController.blueprint)
    app.register_blueprint(EvaluationController.blueprint)
    app.register_blueprint(ReportController.blueprint)
    app.register_blueprint(RubricController.blueprint)
    app.register_blueprint(ReviewController.blueprint)
    app.register_blueprint(AuthController.blueprint)
    # Login + per-session access for every route (see controllers/common.py).
    app.before_request(enforce_access)
    # Initialize auth (LoginManager + bootstrap admin)
    services = app.extensions["services"]
    services.auth.init_app(app)
    register_error_pages(app)
    return app


def register_error_pages(app):
    """Branded pages for missing or forbidden URLs, inside the app shell with a way back."""
    def page(code, heading, message):
        if request.path.startswith("/api/"):
            return jsonify(error=message), code
        parts = request.path.strip("/").split("/")
        in_session = len(parts) >= 2 and parts[0] == "sessions"
        back_url = "/sessions/" + parts[1] if in_session and len(parts) > 2 else "/sessions"
        back_label = "Back to the session" if in_session and len(parts) > 2 else "All sessions"
        return render_template("error.html", title=heading, code=code, heading=heading, message=message,
                               back_url=back_url, back_label=back_label), code

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/sessions/") and "/repositories/" in request.path:
            return page(404, "Repository not found", "This repository isn’t in this session. It may have been deleted, or the link is wrong.")
        if request.path.startswith("/sessions/"):
            return page(404, "Session not found", "This session doesn’t exist. It may have been deleted, or the link is wrong.")
        return page(404, "Page not found", "There is no page at this address. Check the link, or start from the dashboard.")

    @app.errorhandler(403)
    def forbidden(_error):
        return page(403, "You don’t have access", "This session belongs to another instructor and hasn’t been shared with you. Ask its owner or an admin to share it.")


app = WsgiToAsgi(create_app())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "5001")),
                app_dir=str(ROOT), reload=False)
