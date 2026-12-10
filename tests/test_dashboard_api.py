"""Unit tests for the dashboard API: access scoping, review status and model readiness.

Uses a Flask test client with a mocked ServiceContainer — no PostgreSQL or Ollama required.
"""

from unittest.mock import MagicMock, patch

import pytest
from flask import Flask
from flask_login import LoginManager, UserMixin

from services.repository_service import RepositoryService


class _User(UserMixin):
    def __init__(self, admin):
        self.id = "user-1"
        self._admin = admin

    def is_admin(self):
        return self._admin


def _client(admin):
    app = Flask(__name__)
    app.secret_key = "test"
    login = LoginManager(app)
    login.request_loader(lambda _request: _User(admin))
    container = MagicMock()
    container.repositories.dashboard.return_value = {
        "review_total": 2,
    }
    app.extensions["services"] = container
    from controllers.session_controller import session_controller
    app.register_blueprint(session_controller)
    return app.test_client(), container


@pytest.mark.parametrize("admin", [False, True])
def test_dashboard_is_scoped_to_the_caller(admin):
    client, container = _client(admin)
    assert client.get("/api/dashboard").status_code == 200
    container.repositories.dashboard.assert_called_once_with("user-1", admin)


def test_pending_reviews_uses_the_same_count_as_the_queue():
    client, _ = _client(False)
    data = client.get("/api/dashboard").get_json()
    assert data["pending_reviews"] == data["review_total"] == 2


def test_model_status_ready():
    client, _ = _client(False)
    with patch("services.ollama_client.OllamaClient.validate_connectivity", return_value={"connected": True}):
        data = client.get("/api/system/model").get_json()
    assert data["ready"] is True and len(data["models"]) == 2


def test_model_status_unreachable_reports_first_line_only():
    client, _ = _client(False)
    with patch("services.ollama_client.OllamaClient.validate_connectivity",
               side_effect=RuntimeError("Cannot connect to Ollama.\nmore detail")):
        data = client.get("/api/system/model").get_json()
    assert data == {"ready": False, "models": data["models"], "message": "Cannot connect to Ollama."}


@pytest.mark.parametrize("url,expected", [
    ("https://github.com/alice/todo-app", "alice/todo-app"),
    ("https://github.com/alice/todo-app.git/", "alice/todo-app"),
    ("not a url", "not a url"),
    (None, ""),
])
def test_repo_name(url, expected):
    assert RepositoryService._repo_name(url) == expected
