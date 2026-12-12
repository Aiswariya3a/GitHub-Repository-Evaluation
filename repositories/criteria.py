"""Keep a result's per-criterion list in step with its rubric.

A criterion whose AI step failed is scored 0 by the aggregator (it still counts
toward the rubric maximum), but the raw per-criterion list used to drop it. Pages
that add up that list then showed a smaller maximum than the stored score used,
and instructors could not override the very criterion that failed.
"""

NOT_EVALUATED_REMARK = "Criterion was not evaluated"


def criterion_id(entry):
    return entry.get("category_code", ""), entry.get("criterion_key", "")


def complete_criteria(results, rubric_criteria):
    """Return ``results`` plus a zero-score placeholder for each rubric criterion it lacks.

    ``rubric_criteria`` holds dicts with ``category_code``, ``criterion_key``,
    ``max_score`` and optionally ``name``. When the stored results share no
    criterion with the rubric (scored against a different rubric) they are
    returned unchanged: inventing placeholders would mix two rubrics.
    """
    results = [dict(r) for r in (results or [])]
    expected = [dict(c) for c in (rubric_criteria or [])]
    have = {criterion_id(r) for r in results}
    if not expected or (results and not have & {criterion_id(c) for c in expected}):
        return results
    names = {criterion_id(c): c.get("name") for c in expected}
    for r in results:
        if not r.get("name") and names.get(criterion_id(r)):
            r["name"] = names[criterion_id(r)]
    for c in expected:
        if criterion_id(c) in have:
            continue
        results.append({
            "category_code": c.get("category_code", ""),
            "criterion_key": c.get("criterion_key", ""),
            "name": c.get("name") or c.get("criterion_key", ""),
            "score": 0.0,
            "max_score": float(c.get("max_score") or 0),
            "confidence": 0.0,
            "evidence": [],
            "remarks": NOT_EVALUATED_REMARK,
            "confidence_warning": True,
            "not_evaluated": True,
        })
    return results


def find_criterion(results, key):
    """Find an entry by ``"C3.coding_standards"`` or a bare ``"coding_standards"`` key."""
    category, _, name = key.rpartition(".")
    for r in results:
        rk = r.get("criterion_key") or r.get("key", "")
        if rk == key or (rk == name and (not category or r.get("category_code", "") == category)):
            return r
    return None
