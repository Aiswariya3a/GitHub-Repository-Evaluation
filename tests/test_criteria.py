"""Unit tests for keeping a result's criteria in step with its rubric (repositories/criteria.py)."""

from repositories.criteria import NOT_EVALUATED_REMARK, complete_criteria, find_criterion

RUBRIC = [
    {"category_code": "C1", "criterion_key": "structure", "name": "Repository structure", "max_score": 5},
    {"category_code": "C3", "criterion_key": "coding_standards", "name": "Coding standards", "max_score": 5},
]


def test_failed_criterion_is_added_as_not_evaluated():
    results = complete_criteria([{"category_code": "C1", "criterion_key": "structure", "score": 4, "max_score": 5}], RUBRIC)
    assert [r["criterion_key"] for r in results] == ["structure", "coding_standards"]
    added = results[1]
    assert added["not_evaluated"] is True and added["score"] == 0.0 and added["max_score"] == 5.0
    assert added["remarks"] == NOT_EVALUATED_REMARK and added["name"] == "Coding standards"
    # The list now adds up to the rubric maximum the stored total was normalized against.
    assert sum(r["max_score"] for r in results) == 10


def test_complete_results_are_unchanged_apart_from_names():
    stored = [{"category_code": c["category_code"], "criterion_key": c["criterion_key"], "score": 3, "max_score": 5}
              for c in RUBRIC]
    results = complete_criteria(stored, RUBRIC)
    assert len(results) == 2 and not any(r.get("not_evaluated") for r in results)
    assert results[0]["name"] == "Repository structure"
    assert "name" not in stored[0], "the caller's list must not be mutated"


def test_results_from_another_rubric_are_left_alone():
    other = [{"category_code": "Q1A", "criterion_key": "compilation", "score": 3, "max_score": 4}]
    assert complete_criteria(other, RUBRIC) == other


def test_no_results_get_every_criterion_as_not_evaluated():
    assert all(r["not_evaluated"] for r in complete_criteria([], RUBRIC))


def test_find_criterion_by_full_key_bare_key_and_legacy_key():
    results = [{"category_code": "C1", "criterion_key": "readability"},
               {"category_code": "C3", "criterion_key": "readability"},
               {"key": "Q1A.compilation"}]
    assert find_criterion(results, "C3.readability") is results[1]
    assert find_criterion(results, "readability") is results[0]
    assert find_criterion(results, "Q1A.compilation") is results[2]
    assert find_criterion(results, "C9.readability") is None
