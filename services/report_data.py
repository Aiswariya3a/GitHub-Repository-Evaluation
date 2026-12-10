"""What a PDF report says, gathered with the same rules the app uses on screen.

One source for each fact: the mark is the stored normalized_to_20 (already including reviewed
scores), the status follows the session page's order, criteria the AI couldn't score are shown
as such, and repositories without an AI score are left out of averages instead of counting as 0.
"""

from datetime import datetime, timezone

from controllers.common import _batch_commit_counts, mark_band
from database import connect
from services import assignment_settings
from services.repository_service import RepositoryService
from services.review_service import ReviewService
from services.rubric_service import RubricService

SIMILARITY_ALERT = 0.8
_FAILED_SUMMARY = ("feedback generation failed", "schema validation failed")


def humanize(key):
    text = str(key or "").replace("_", " ").replace("-", " ").strip()
    return text[:1].upper() + text[1:] if text else "Unnamed"


def criterion_name(name, key):
    """The rubric's name for a criterion; many rubrics store the key itself as the name."""
    name = str(name or "").strip()
    return humanize(key) if not name or name == key or ("_" in name and " " not in name) else name


def repository_status(row):
    """The single label shown for a repository; same order as the session page's cards."""
    if row["status"] == "Evaluating":
        return "Running"
    if row["status"] == "Failed":
        return "Failed"
    if row["status"] == "Pending":
        return "Not evaluated"
    if row.get("rubric_mismatch"):
        return "Scored with another rubric"
    if row.get("review_status") == "in_review":
        return "In review"
    if row.get("review_status") == "pending":
        return "Awaiting review"
    if row.get("review_status") == "reviewed":
        return "Reviewed"
    return mark_band(row.get("mark"))


def is_provisional(row):
    """A mark that may still change: awaiting/in review, or with criteria the AI couldn't score."""
    if row.get("rubric_mismatch"):
        return False  # not "may change": unusable until re-evaluated, and reported as such
    return row.get("mark") is not None and (
        row.get("review_status") in ("pending", "in_review") or row.get("not_scored_count", 0) > 0)


def _user_names(ids):
    ids = sorted({str(i) for i in ids if i})
    if not ids:
        return {}
    try:
        with connect() as db:
            rows = db.execute("SELECT id::text id, display_name FROM users WHERE id::text = ANY(%s)", (ids,)).fetchall()
        return {r["id"]: r["display_name"] for r in rows}
    except Exception:
        return {}


def _rubric_layout(rubric):
    """[(code, name, max, [(key, name, max)])] in the rubric's own order."""
    out = []
    for cat in (rubric or {}).get("categories", []):
        crits = [(c["criterion_key"], criterion_name(c.get("name"), c["criterion_key"]), float(c.get("max_score") or 0))
                 for c in cat.get("criteria", [])]
        out.append((cat["code"], cat.get("name") or cat["code"], float(cat.get("max_score") or sum(c[2] for c in crits)), crits))
    return out


def _criteria(result, layout, overrides, names):
    """Criterion rows grouped by rubric category, with the AI's own score kept next to a reviewed one."""
    results = result.get("criterion_results") or []
    by_key = {}
    for r in results:
        by_key[(r.get("category_code"), r.get("criterion_key"))] = r
    # The earliest override holds the AI's score; the latest holds the instructor's final reason.
    first, last = {}, {}
    for o in sorted(overrides, key=lambda o: o.get("created_at") or datetime.min.replace(tzinfo=timezone.utc)):
        key = str(o.get("criterion_key") or "")
        first.setdefault(key, o)
        last[key] = o

    def override_for(code, key):
        for k in (f"{code}.{key}", key):
            if k in last:
                return first[k], last[k]
        return None, None

    groups = []
    known = set()
    for code, cat_name, cat_max, crits in layout:
        rows = []
        for key, name, maximum in crits:
            known.add((code, key))
            rows.append(_criterion_row(by_key.get((code, key)), name, maximum, *override_for(code, key), names))
        groups.append({"code": code, "name": cat_name, "max": cat_max, "rows": rows,
                       "score": sum(r["score"] or 0 for r in rows)})
    extra = [r for r in results if (r.get("category_code"), r.get("criterion_key")) not in known]
    if extra:  # scored with criteria the rubric doesn't have (rubric mismatch): show them as they are
        rows = [_criterion_row(r, humanize(r.get("criterion_key")), float(r.get("max_score") or 0),
                               *override_for(r.get("category_code"), r.get("criterion_key")), names) for r in extra]
        groups.append({"code": "", "name": "Criteria not in this rubric", "max": sum(r["max"] for r in rows),
                       "rows": rows, "score": sum(r["score"] or 0 for r in rows)})
    return groups


def _criterion_row(r, name, maximum, first, last, names):
    not_scored = r is None or bool(r.get("not_evaluated"))
    score = None if r is None else float(r.get("score") or 0)
    row = {"name": name, "max": maximum, "score": score, "not_scored": not_scored and last is None,
           "remarks": (r or {}).get("remarks") or "", "confidence": (r or {}).get("confidence"),
           "ai_score": score, "changed": False, "reason": "", "reviewer": "", "reviewed_at": None}
    if last is not None:
        ai = first.get("original_score")
        row.update(ai_score=None if ai is None else float(ai), score=float(last.get("overridden_score") or 0),
                   reason=last.get("reasoning") or "", reviewed_at=last.get("created_at"),
                   reviewer=names.get(str(last.get("overridden_by")), "" if len(str(last.get("overridden_by"))) > 30
                                      else str(last.get("overridden_by") or "")))
        row["changed"] = row["ai_score"] is None or abs(row["ai_score"] - row["score"]) > 1e-9
        if not_scored and row["ai_score"] == 0:
            row["ai_score"] = None  # the AI never scored it; 0 was only a placeholder
    return row


def collect(session_id, repository_ids=None):
    """Everything a session report (or one repository's report, via repository_ids) shows."""
    store = RepositoryService()
    sessions = store.sessions
    session = sessions.get(session_id)
    if not session:
        raise LookupError("Session not found.")
    rubrics, reviews = RubricService(), ReviewService()
    session_rubric = rubrics.get_version(session["rubric_version_id"]) if session.get("rubric_version_id") else None
    layouts = {}

    def layout_for(version_id):
        if version_id not in layouts:
            layouts[version_id] = (rubrics.get_version(version_id) if version_id else None) or session_rubric or {}
        return layouts[version_id]

    states = store.repository.review_states(session_id)
    all_rows = store.list_repositories(session_id)
    commits = _batch_commit_counts([r["id"] for r in all_rows])
    similar = [p for p in (store.plagiarism(session_id) or []) if float(p.get("similarity") or 0) >= SIMILARITY_ALERT]
    wanted = {str(i) for i in repository_ids} if repository_ids else None

    repos = []
    for r in all_rows:
        rid = str(r["id"])
        st = states.get(rid) or {}
        data = r.get("repo_data") or {}
        row = {
            "id": rid, "roll": str(r.get("roll_number") or "").strip(), "url": r.get("repo_url") or "",
            "status": r["status"], "error": r.get("error") or "",
            "mark": st.get("mark"), "points": st.get("points"), "max_points": st.get("max_points"),
            "review_status": st.get("review_status"), "rubric_mismatch": bool(st.get("rubric_mismatch")),
            # With another rubric's criteria every rubric criterion looks "not scored": that says nothing.
            "not_scored_count": 0 if st.get("rubric_mismatch") else int(st.get("unevaluated_count") or 0),
            "commits": max(int(data.get("commit_count") or 0), int(commits.get(rid) or 0)),
            "public": data.get("public"), "readme": data.get("readme_exists"),
            "checks": [], "groups": [], "summary": "", "strengths": [], "weaknesses": [],
            "evaluated_at": None, "rubric": None, "similar": [],
        }
        row["band"] = mark_band(row["mark"]) if row["mark"] is not None else None
        row["label"] = repository_status(row)
        row["provisional"] = is_provisional(row)
        row["similar"] = sorted(
            [{"roll": p["roll2"] if str(p.get("roll1")).strip().upper() == row["roll"].upper() else p["roll1"],
              "similarity": float(p["similarity"])} for p in similar
             if row["roll"].upper() in (str(p.get("roll1")).strip().upper(), str(p.get("roll2")).strip().upper())],
            key=lambda x: -x["similarity"])
        if wanted is None or rid in wanted:
            result = store.evaluations.get_evaluation_result(rid, session_id) if r["status"] == "Completed" else None
            if result:
                rubric = layout_for(result.get("rubric_version_id"))
                overrides = reviews.get_overrides(rid, session_id) or []
                names = _user_names(o.get("overridden_by") for o in overrides)
                row["groups"] = _criteria(result, _rubric_layout(rubric), overrides, names)
                if row["rubric_mismatch"]:
                    # Only the scores as recorded; the rubric's own criteria were never scored.
                    row["groups"] = [dict(g, name="Scores as recorded (criteria from another rubric)")
                                     for g in row["groups"] if not g["code"]] or row["groups"]
                row["rubric"] = {"name": rubric.get("name") or "Unnamed rubric", "version": rubric.get("version")}
                row["checks"] = result.get("assignment_checks") or []
                feedback = result.get("feedback") or {}
                summary = str(feedback.get("summary") or "").strip()
                row["summary"] = "" if summary.lower().startswith(_FAILED_SUMMARY) else summary
                row["strengths"] = [s for s in feedback.get("strengths") or [] if isinstance(s, dict)][:5]
                row["weaknesses"] = [s for s in feedback.get("weaknesses") or [] if isinstance(s, dict)][:5]
                row["evaluated_at"] = result.get("evaluation_completed_at")
        repos.append(row)
    repos.sort(key=lambda x: x["roll"].upper())

    scored = [x["mark"] for x in repos if x["mark"] is not None]
    settings = session.get("settings") or {}
    return {
        "session": {"id": str(session["id"]), "name": session["name"], "description": session.get("description") or "",
                    "status": session.get("status"),
                    "rubric": {"name": session.get("rubric_name") or (session_rubric or {}).get("name") or "No rubric",
                               "version": session.get("rubric_version")},
                    "setup": assignment_settings.summary(settings), "settings": settings},
        "summary": {
            "total": len(repos), "scored": len(scored),
            "average": round(sum(scored) / len(scored), 1) if scored else None,
            "highest": max(scored) if scored else None, "lowest": min(scored) if scored else None,
            "awaiting_review": sum(1 for x in repos if x["review_status"] in ("pending", "in_review")),
            "reviewed": sum(1 for x in repos if x["review_status"] == "reviewed"),
            "provisional": sum(1 for x in repos if x["provisional"]),
            "mismatch": sum(1 for x in repos if x["rubric_mismatch"]),
            "no_ai_score": sum(1 for x in repos if x["status"] == "Completed" and x["mark"] is None),
            "not_evaluated": sum(1 for x in repos if x["status"] in ("Pending", "Evaluating", "Failed")),
            "similar_pairs": len(similar),
            "checks": sum(1 for x in repos for c in x["checks"] if c.get("level") == "review"),
        },
        "repositories": repos,
        "generated_at": datetime.now(timezone.utc),
    }
