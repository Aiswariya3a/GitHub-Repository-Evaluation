"""Unit tests for ReviewController API endpoints (Phase 11 — HITL).

Uses a Flask test client with a mocked ServiceContainer — no PostgreSQL required.
"""

from unittest.mock import MagicMock

import pytest
from flask import Flask
from flask_login import LoginManager, UserMixin


class _User(UserMixin):
    id = "user-1"


@pytest.fixture
def client():
    app = Flask(__name__)
    app.secret_key = "test"
    # Routes require a login (Phase 14); authenticate every request as user-1.
    login = LoginManager(app)
    login.request_loader(lambda _request: _User())
    reviews = MagicMock()
    container = MagicMock()
    container.reviews = reviews
    app.extensions["services"] = container
    from controllers.review_controller import review_controller
    app.register_blueprint(review_controller)
    return app.test_client(), reviews


class TestListQueue:
    def test_returns_queue_total_and_pending(self, client):
        test_client, reviews = client
        reviews.list_queue.return_value = [{"id": 1}, {"id": 2}]
        reviews.pending_count.return_value = 3

        resp = test_client.get("/api/reviews/session-1")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data == {"queue": [{"id": 1}, {"id": 2}], "total": 2, "pending": 3}
        reviews.list_queue.assert_called_once_with("session-1", None)

    def test_passes_status_filter(self, client):
        test_client, reviews = client
        reviews.list_queue.return_value = []
        reviews.pending_count.return_value = 0

        test_client.get("/api/reviews/session-1?status=pending")
        reviews.list_queue.assert_called_once_with("session-1", "pending")


class TestReviewDetail:
    def test_returns_queue_evaluation_overrides_audit(self, client):
        test_client, reviews = client
        reviews.get_queue_entry.return_value = {"id": "q1"}
        reviews.get_overrides.return_value = [{"id": "ov1"}]
        reviews.get_audit_trail.return_value = [{"id": "au1"}]

        resp = test_client.get("/api/reviews/session-1/repo-1")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["queue"] == {"id": "q1"}
        assert data["overrides"] == [{"id": "ov1"}]
        assert data["audit"] == [{"id": "au1"}]


class TestStartReview:
    def test_404_when_not_queued(self, client):
        test_client, reviews = client
        reviews.get_queue_entry.return_value = None

        resp = test_client.post("/api/reviews/session-1/repo-1/start")
        assert resp.status_code == 404
        assert "not found in review queue" in resp.get_json()["error"]

    def test_409_when_not_pending(self, client):
        test_client, reviews = client
        reviews.get_queue_entry.return_value = {"status": "in_review"}

        resp = test_client.post("/api/reviews/session-1/repo-1/start")
        assert resp.status_code == 409
        assert "cannot be started" in resp.get_json()["error"]
        reviews.start_review.assert_not_called()

    def test_200_on_success(self, client):
        test_client, reviews = client
        reviews.get_queue_entry.return_value = {"status": "pending"}

        resp = test_client.post("/api/reviews/session-1/repo-1/start")
        assert resp.status_code == 200
        assert resp.get_json() == {"status": "in_review"}
        reviews.start_review.assert_called_once_with("repo-1", "session-1", user_id="user-1")


class TestSubmitOverride:
    def test_400_when_score_missing(self, client):
        test_client, reviews = client

        resp = test_client.post(
            "/api/reviews/session-1/repo-1/override",
            json={"criterion_key": "Q1A.x", "reasoning": "because"},
        )
        assert resp.status_code == 400
        assert "overridden_score is required" in resp.get_json()["error"]
        reviews.override_score.assert_not_called()

    def test_500_on_service_exception(self, client):
        test_client, reviews = client
        reviews.override_score.side_effect = RuntimeError("db down")

        resp = test_client.post(
            "/api/reviews/session-1/repo-1/override",
            json={"criterion_key": "Q1A.x", "overridden_score": 4.0, "reasoning": "because"},
        )
        assert resp.status_code == 500
        assert "db down" in resp.get_json()["error"]

    def test_400_when_score_is_out_of_range_or_not_a_number(self, client):
        test_client, reviews = client
        reviews.override_score.side_effect = ValueError("Score must be between 0 and 5 for this criterion.")
        resp = test_client.post("/api/reviews/session-1/repo-1/override",
                                json={"criterion_key": "C3.x", "overridden_score": 8, "reasoning": "r"})
        assert resp.status_code == 400 and "between 0 and 5" in resp.get_json()["error"]
        resp = test_client.post("/api/reviews/session-1/repo-1/override",
                                json={"criterion_key": "C3.x", "overridden_score": "eight", "reasoning": "r"})
        assert resp.status_code == 400

    def test_200_on_success(self, client):
        test_client, reviews = client
        reviews.override_score.return_value = {"id": "ov1"}

        resp = test_client.post(
            "/api/reviews/session-1/repo-1/override",
            json={"criterion_key": "Q1A.compilation", "overridden_score": "4.0", "reasoning": "Corrected"},
        )
        assert resp.status_code == 200
        assert resp.get_json() == {"id": "ov1"}
        reviews.override_score.assert_called_once_with(
            "repo-1", "session-1", "Q1A.compilation", 4.0, "Corrected", user_id="user-1"
        )


class TestCompleteReview:
    def test_404_when_not_queued(self, client):
        test_client, reviews = client
        reviews.get_queue_entry.return_value = None

        resp = test_client.post("/api/reviews/session-1/repo-1/complete")
        assert resp.status_code == 404
        reviews.complete_review.assert_not_called()

    def test_200_on_success(self, client):
        test_client, reviews = client
        reviews.get_queue_entry.return_value = {"status": "in_review"}

        resp = test_client.post("/api/reviews/session-1/repo-1/complete")
        assert resp.status_code == 200
        assert resp.get_json() == {"status": "reviewed"}
        reviews.complete_review.assert_called_once_with("repo-1", "session-1", user_id="user-1")


class TestAuditTrail:
    def test_returns_audit(self, client):
        test_client, reviews = client
        reviews.get_audit_trail.return_value = [{"action": "score_override"}]

        resp = test_client.get("/api/reviews/session-1/repo-1/audit")
        assert resp.status_code == 200
        assert resp.get_json() == {"audit": [{"action": "score_override"}]}
