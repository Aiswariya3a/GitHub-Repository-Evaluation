"""Session page data: one mark per repository, review-aware counts, and branded error pages."""

from unittest.mock import MagicMock, patch

import pytest
from flask import Flask
from flask_login import LoginManager

from controllers.common import mark_band, session_context


@pytest.mark.parametrize("mark,band", [(None, "No AI score"), (17, "Strong"), (12, "On track"), (8, "Borderline"), (7.9, "At risk")])
def test_mark_band_matches_dashboard_bands(mark, band):
    assert mark_band(mark) == band


class _User:
    is_authenticated, is_active, is_anonymous, id = True, True, False, "u1"
    def get_id(self): return self.id
    def is_admin(self): return False


def _context(repos, states):
    app = Flask(__name__)
    app.secret_key = "t"
    LoginManager(app).request_loader(lambda _r: _User())
    container = MagicMock()
    container.sessions.get_session.return_value = {"id": "s1", "name": "S"}
    container.sessions.can_access.return_value = True
    container.repositories.list_repositories.return_value = repos
    container.repositories.repository.review_states.return_value = states
    container.repositories.plagiarism.return_value = []
    app.extensions["services"] = container
    with app.test_request_context("/"), patch("controllers.common._batch_commit_counts", return_value={}):
        from flask_login import login_user
        login_user(_User())
        return session_context("s1")


def _repo(i, status="Completed"):
    return {"id": i, "status": status, "repo_url": "https://github.com/a/" + i, "repo_data": {}, "evaluation_data": {}}


def test_summary_counts_reviews_and_ignores_unscored_marks():
    repos = [_repo("a"), _repo("b"), _repo("c"), _repo("d", "Failed")]
    states = {"a": {"mark": 12.0, "review_status": "pending"},
              "b": {"mark": 16.0, "review_status": "reviewed"},
              "c": {"mark": None}}  # imported record without an AI score
    _, rows, summary, _ = _context(repos, states)
    by_id = {r["id"]: r for r in rows}
    assert by_id["c"]["normalized"] is None and by_id["c"]["display_status"] == "No AI score"
    assert by_id["a"]["needs_review"] and by_id["b"]["has_review"]
    assert summary["average"] == 14.0 and summary["scored"] == 2
    assert summary["awaiting_review"] == 1 and summary["needs_action"] == 2  # one to review + one failed
    assert summary["queued"] == 2 and summary["reviewed"] == 1


def test_summary_average_is_none_without_ai_marks():
    _, _, summary, _ = _context([_repo("a")], {"a": {"mark": None}})
    assert summary["average"] is None and summary["needs_action"] == 0


def _app():
    with patch("services.container.ServiceContainer.build", return_value=MagicMock()):
        from app import create_app
        return create_app(MagicMock())


def test_missing_page_is_branded_for_people_and_json_for_the_api():
    app = _app()
    LoginManager(app).user_loader(lambda _id: None)  # the real auth service sets this up
    client = app.test_client()
    page = client.get("/no-such-page")
    api = client.get("/api/no-such-thing")
    assert page.status_code == 404 and b"Page not found" in page.data and b"Dashboard" in page.data
    assert api.status_code == 404 and api.get_json()["error"]
