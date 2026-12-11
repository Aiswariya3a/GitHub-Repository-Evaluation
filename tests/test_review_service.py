"""Unit tests for ReviewService (Phase 11 — HITL Data Model & Backend).

All tests inject mock repositories via constructor — no PostgreSQL required.
"""

from unittest.mock import MagicMock

import pytest

from services.review_service import ReviewService


@pytest.fixture
def repos():
    return {
        "review_queue": MagicMock(),
        "score_overrides": MagicMock(),
        "audit_log": MagicMock(),
        "evaluations": MagicMock(),
    }


@pytest.fixture
def svc(repos):
    return ReviewService(
        review_queue=repos["review_queue"],
        score_overrides=repos["score_overrides"],
        audit_log=repos["audit_log"],
        evaluations=repos["evaluations"],
    )


class TestAutoQueueRepository:
    def test_no_low_confidence_returns_none(self, svc, repos):
        svc.evaluation_has_low_confidence = MagicMock(return_value=False)
        result = svc.auto_queue_repository("repo-1", "session-1")
        assert result is None
        repos["review_queue"].add.assert_not_called()
        repos["audit_log"].append.assert_not_called()

    def test_already_queued_returns_none(self, svc, repos):
        svc.evaluation_has_low_confidence = MagicMock(return_value=True)
        repos["review_queue"].get.return_value = {"id": "queue-1"}
        result = svc.auto_queue_repository("repo-1", "session-1")
        assert result is None
        repos["review_queue"].add.assert_not_called()

    def test_auto_queues_and_audits(self, svc, repos):
        svc.evaluation_has_low_confidence = MagicMock(return_value=True)
        repos["review_queue"].get.return_value = None
        repos["review_queue"].add.return_value = {"id": "queue-1"}
        result = svc.auto_queue_repository("repo-1", "session-1")
        assert result == {"id": "queue-1"}
        repos["review_queue"].add.assert_called_once_with("repo-1", "session-1", "low_confidence")
        repos["audit_log"].append.assert_called_once()
        kwargs = repos["audit_log"].append.call_args
        assert kwargs.args[2] == "auto_queued"
        assert kwargs.kwargs["performed_by"] == "system"

    def test_default_flag_reason_is_low_confidence(self, svc, repos):
        svc.evaluation_has_low_confidence = MagicMock(return_value=True)
        repos["review_queue"].get.return_value = None
        svc.auto_queue_repository("repo-1", "session-1")
        add_call = repos["review_queue"].add.call_args
        assert add_call.args == ("repo-1", "session-1", "low_confidence")


class TestStartCompleteReview:
    def test_start_review_audits_on_success(self, svc, repos):
        repos["review_queue"].set_status.return_value = True
        ok = svc.start_review("repo-1", "session-1", user_id="user-1")
        assert ok is True
        repos["review_queue"].set_status.assert_called_once_with(
            "repo-1", "session-1", "in_review", reviewer="user-1")
        repos["audit_log"].append.assert_called_once_with(
            "repo-1", "session-1", "review_started",
            old_value="pending", new_value="in_review",
            reasoning="", performed_by="user-1", user_id="user-1",
        )

    def test_start_review_no_audit_on_failure(self, svc, repos):
        repos["review_queue"].set_status.return_value = False
        ok = svc.start_review("repo-1", "session-1")
        assert ok is False
        repos["audit_log"].append.assert_not_called()

    def test_complete_review_audits_on_success(self, svc, repos):
        repos["review_queue"].set_status.return_value = True
        ok = svc.complete_review("repo-1", "session-1")
        assert ok is True
        repos["audit_log"].append.assert_called_once_with(
            "repo-1", "session-1", "review_completed",
            old_value="in_review", new_value="reviewed",
            reasoning="", performed_by="instructor", user_id=None,
        )

    def test_complete_review_no_audit_on_failure(self, svc, repos):
        repos["review_queue"].set_status.return_value = False
        ok = svc.complete_review("repo-1", "session-1")
        assert ok is False
        repos["audit_log"].append.assert_not_called()


class TestOverrideScore:
    def test_extracts_original_score_and_audits(self, svc, repos):
        repos["evaluations"].get_evaluation_result.return_value = {
            "criterion_results": [
                {"key": "Q1A.compilation", "score": 3.5},
                {"criterion_key": "other", "score": 1.0},
            ]
        }
        repos["score_overrides"].create.return_value = {"id": "ov-1"}
        record = svc.override_score(
            "repo-1", "session-1", "Q1A.compilation", 4.0, "Corrected", user_id="user-1"
        )
        assert record == {"id": "ov-1"}
        repos["score_overrides"].create.assert_called_once_with(
            "repo-1", "session-1", "Q1A.compilation",
            3.5, 4.0, "Corrected", "user-1", user_id="user-1",
        )
        repos["audit_log"].append.assert_called_once()
        audit_kwargs = repos["audit_log"].append.call_args
        assert audit_kwargs.args[2] == "score_override"
        assert audit_kwargs.kwargs["old_value"] == "3.5"
        assert audit_kwargs.kwargs["new_value"] == "4.0"
        repos["evaluations"].apply_override.assert_called_once_with(
            "repo-1", "session-1", "Q1A.compilation", 4.0
        )

    @pytest.mark.parametrize("result", [None, {}, {"criterion_results": [{"criterion_key": "other", "score": 1}]}])
    def test_unknown_criterion_is_refused_and_nothing_recorded(self, svc, repos, result):
        repos["evaluations"].get_evaluation_result.return_value = result
        with pytest.raises(ValueError, match="Unknown criterion"):
            svc.override_score("repo-1", "session-1", "Q1A.x", 2.0, "reason")
        repos["score_overrides"].create.assert_not_called()
        repos["evaluations"].apply_override.assert_not_called()

    def test_original_score_found_by_category_and_key(self, svc, repos):
        repos["evaluations"].get_evaluation_result.return_value = {"criterion_results": [
            {"category_code": "C1", "criterion_key": "readability", "score": 1.0, "max_score": 5},
            {"category_code": "C3", "criterion_key": "readability", "score": 2.5, "max_score": 5}]}
        svc.override_score("repo-1", "session-1", "C3.readability", 4.0, "reason")
        assert repos["score_overrides"].create.call_args.args[3] == 2.5

    @pytest.mark.parametrize("score", [-0.5, 5.5])
    def test_score_outside_criterion_range_is_refused(self, svc, repos, score):
        repos["evaluations"].get_evaluation_result.return_value = {"criterion_results": [
            {"category_code": "C3", "criterion_key": "readability", "score": 2.5, "max_score": 5}]}
        with pytest.raises(ValueError, match="between 0 and 5"):
            svc.override_score("repo-1", "session-1", "C3.readability", score, "reason")
        repos["score_overrides"].create.assert_not_called()


class TestDelegation:
    def test_get_overrides_delegates(self, svc, repos):
        svc.get_overrides("repo-1", "session-1")
        repos["score_overrides"].list_by_repository.assert_called_once_with("repo-1", "session-1")

    def test_get_audit_trail_delegates(self, svc, repos):
        svc.get_audit_trail("repo-1", "session-1")
        repos["audit_log"].list_by_repository.assert_called_once_with("repo-1", "session-1")

    def test_list_queue_delegates(self, svc, repos):
        svc.list_queue("session-1", "pending")
        repos["review_queue"].list_by_session.assert_called_once_with("session-1", "pending")

    def test_pending_count_delegates(self, svc, repos):
        svc.pending_count("session-1")
        repos["review_queue"].pending_count.assert_called_once_with("session-1")

    def test_get_queue_entry_delegates(self, svc, repos):
        svc.get_queue_entry("repo-1", "session-1")
        repos["review_queue"].get.assert_called_once_with("repo-1", "session-1")

    def test_get_all_audit_logs_delegates(self, svc, repos):
        svc.get_all_audit_logs("session-1", "score_override")
        repos["audit_log"].list_all.assert_called_once_with("session-1", "score_override", 50, 0)

    def test_get_distinct_actions_delegates(self, svc, repos):
        repos["audit_log"].distinct_actions.return_value = ["a", "b"]
        assert svc.get_distinct_actions() == ["a", "b"]


class TestHasReviewOverride:
    def test_true_when_overrides_exist(self, svc, repos):
        repos["score_overrides"].list_by_repository.return_value = [{"id": 1}]
        assert svc.has_review_override("repo-1", "session-1") is True

    def test_false_when_no_overrides(self, svc, repos):
        repos["score_overrides"].list_by_repository.return_value = []
        assert svc.has_review_override("repo-1", "session-1") is False


class TestEvaluationHasLowConfidence:
    def test_no_row_returns_false(self, svc):
        with pytest.MonkeyPatch.context() as m:
            m.setattr("database.connect", _fake_connect(None))
            assert svc.evaluation_has_low_confidence("repo-1") is False

    def test_null_lcc_returns_false(self, svc):
        with pytest.MonkeyPatch.context() as m:
            m.setattr("database.connect", _fake_connect({"low_confidence_criteria": None}))
            assert svc.evaluation_has_low_confidence("repo-1") is False

    def test_empty_list_returns_false(self, svc):
        with pytest.MonkeyPatch.context() as m:
            m.setattr("database.connect", _fake_connect({"low_confidence_criteria": []}))
            assert svc.evaluation_has_low_confidence("repo-1") is False

    def test_nonempty_list_returns_true(self, svc):
        with pytest.MonkeyPatch.context() as m:
            m.setattr("database.connect", _fake_connect({"low_confidence_criteria": ["crit-1"]}))
            assert svc.evaluation_has_low_confidence("repo-1") is True

    def test_blank_string_returns_false(self, svc):
        with pytest.MonkeyPatch.context() as m:
            m.setattr("database.connect", _fake_connect({"low_confidence_criteria": "  "}))
            assert svc.evaluation_has_low_confidence("repo-1") is False

    def test_nonempty_string_returns_true(self, svc):
        with pytest.MonkeyPatch.context() as m:
            m.setattr("database.connect", _fake_connect({"low_confidence_criteria": "crit-1"}))
            assert svc.evaluation_has_low_confidence("repo-1") is True


class TestNeedsReview:
    def test_no_entry_returns_false(self, svc, repos):
        repos["review_queue"].get.return_value = None
        assert svc.needs_review("repo-1", "session-1") is False

    def test_pending_returns_true(self, svc, repos):
        repos["review_queue"].get.return_value = {"status": "pending"}
        assert svc.needs_review("repo-1", "session-1") is True

    def test_in_review_returns_true(self, svc, repos):
        repos["review_queue"].get.return_value = {"status": "in_review"}
        assert svc.needs_review("repo-1", "session-1") is True

    def test_reviewed_returns_false(self, svc, repos):
        repos["review_queue"].get.return_value = {"status": "reviewed"}
        assert svc.needs_review("repo-1", "session-1") is False


def _fake_connect(row):
    """Return a connect() callable yielding a fake DB whose fetchone returns row."""

    class FakeDB:
        def __init__(self):
            self.captured = None

        def execute(self, sql, params=None):
            self.captured = params
            return self

        def fetchone(self):
            return row

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def connect():
        return FakeDB()

    return connect
