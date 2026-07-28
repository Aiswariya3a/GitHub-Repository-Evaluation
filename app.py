import os
from pathlib import Path

from asgiref.wsgi import WsgiToAsgi
from dotenv import load_dotenv
from flask import Flask

load_dotenv()

from controllers import (AuthController, EvaluationController, ReportController,
                         RepositoryController, RubricController, SessionController, ReviewController)
from services.container import ServiceContainer


ROOT = Path(__file__).resolve().parent
# All HTTP routes are registered through controller blueprints; touching this
# factory also guarantees Flask reloads versioned rubric and dashboard changes.


def create_app(service_container=None):
    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET_KEY", os.urandom(24).hex())
    app.extensions["services"] = service_container or ServiceContainer.build(ROOT)
    app.register_blueprint(SessionController.blueprint)
    app.register_blueprint(RepositoryController.blueprint)
    app.register_blueprint(EvaluationController.blueprint)
    app.register_blueprint(ReportController.blueprint)
    app.register_blueprint(RubricController.blueprint)
    app.register_blueprint(ReviewController.blueprint)
    app.register_blueprint(AuthController.blueprint)
    # Initialize auth (LoginManager + bootstrap admin)
    services = app.extensions["services"]
    services.auth.init_app(app)
    return app


app = WsgiToAsgi(create_app())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=5001, reload=False)
