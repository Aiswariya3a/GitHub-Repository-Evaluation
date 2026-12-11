"""PDF report: the same rules as the app, and text from students or the AI can't break it."""

import base64
import re
import zlib
from datetime import datetime, timezone

import pytest

import pdf_gen
from services import report_data as rd


def row(**kw):
    base = {"status": "Completed", "mark": 12.0, "review_status": None, "rubric_mismatch": False, "not_scored_count": 0}
    return {**base, **kw}


@pytest.mark.parametrize("kw,label", [
    ({"status": "Evaluating"}, "Evaluating"), ({"status": "Failed"}, "Failed"), ({"status": "Pending"}, "Not evaluated"),
    ({"rubric_mismatch": True, "review_status": "pending"}, "Needs re-evaluation"),
    ({"review_status": "in_review"}, "Review started"), ({"review_status": "pending"}, "Needs review"),
    ({"review_status": "reviewed"}, "Reviewed"), ({"mark": 17.0}, "Strong"), ({"mark": None}, "No AI score"),
])
def test_status_matches_the_session_page(kw, label):
    assert rd.repository_status(row(**kw)) == label


def test_provisional_marks():
    assert rd.is_provisional(row(review_status="pending"))
    assert rd.is_provisional(row(not_scored_count=1))
    assert not rd.is_provisional(row(review_status="reviewed"))
    assert not rd.is_provisional(row(mark=None, review_status="pending"))


LAYOUT = [("C1", "Documentation", 10.0, [("readme_quality", "Readme quality", 5.0), ("code_comments", "Code comments", 5.0)])]


def test_criteria_keep_the_ai_score_next_to_the_reviewed_one():
    result = {"criterion_results": [
        {"category_code": "C1", "criterion_key": "readme_quality", "score": 4.0, "remarks": "ok"},
        {"category_code": "C1", "criterion_key": "code_comments", "score": 0, "not_evaluated": True},
    ]}
    t1, t2 = datetime(2026, 7, 1, tzinfo=timezone.utc), datetime(2026, 7, 2, tzinfo=timezone.utc)
    overrides = [  # newest first, as the repository returns them; the first one holds the AI's score
        {"criterion_key": "C1.readme_quality", "original_score": 1, "overridden_score": 4, "reasoning": "second look",
         "overridden_by": "u1", "created_at": t2},
        {"criterion_key": "C1.readme_quality", "original_score": 2, "overridden_score": 1, "reasoning": "first",
         "overridden_by": "u1", "created_at": t1},
    ]
    (group,) = rd._criteria(result, LAYOUT, overrides, {"u1": "Dr. Rao"})
    readme, comments = group["rows"]
    assert readme["ai_score"] == 2 and readme["score"] == 4 and readme["changed"] and readme["reason"] == "second look"
    assert readme["reviewer"] == "Dr. Rao"
    assert comments["not_scored"] and group["score"] == 4


def test_scores_from_another_rubric_are_shown_separately():
    result = {"criterion_results": [{"category_code": "Q1", "criterion_key": "menu", "score": 3, "max_score": 4}]}
    groups = rd._criteria(result, LAYOUT, [], {})
    assert groups[-1]["name"] == "Criteria not in this rubric" and groups[-1]["rows"][0]["name"] == "Menu"
    assert all(r["not_scored"] for r in groups[0]["rows"])


def _repo(**kw):
    r = {"id": "r1", "roll": "711724UAD149", "url": "https://github.com/a/b", "status": "Completed", "error": "",
         "mark": 12.7, "points": 31.7, "max_points": 50, "band": "On track", "label": "Needs review", "provisional": True,
         "review_status": "pending", "rubric_mismatch": False, "not_scored_count": 1, "commits": 98, "public": True,
         "readme": False, "evaluated_at": datetime(2026, 7, 18, tzinfo=timezone.utc),
         "rubric": {"name": "Common <Repo> & Co", "version": 1},
         "checks": [{"code": "x", "level": "review", "title": "2 people committed", "detail": "a & b <script>"}],
         "summary": "Uses <stdio.h> & printf().",
         "strengths": [{"area": "file_organization", "description": "Clear <src> layout"}], "weaknesses": [],
         "similar": [{"roll": "711724UAD150", "similarity": 0.91}],
         "groups": [{"code": "C1", "name": "Documentation", "max": 10, "score": 4, "rows": [
             {"name": "Readme <quality>", "max": 5, "score": 4, "not_scored": False, "remarks": "No README.md; see <b>",
              "confidence": 0.3, "ai_score": 2, "changed": True, "reason": "found docs/ & wiki", "reviewer": "Dr. <Rao>",
              "reviewed_at": datetime(2026, 7, 19, tzinfo=timezone.utc)},
             {"name": "Code comments", "max": 5, "score": 0, "not_scored": True, "remarks": "", "confidence": None,
              "ai_score": None, "changed": False, "reason": "", "reviewer": "", "reviewed_at": None}]}]}
    return {**r, **kw}


def _data(repos):
    return {"session": {"id": "s", "name": "Batch <A> & B", "description": "", "status": "Active",
                        "rubric": {"name": "Common", "version": 1}, "setup": ["Individual", "AI allowed if disclosed"],
                        "settings": {"deadline": "2026-08-01T00:00:00Z"}},
            "summary": {"total": len(repos), "scored": 1, "average": 12.7, "highest": 12.7, "lowest": 12.7,
                        "awaiting_review": 1, "reviewed": 0, "provisional": 1, "mismatch": 0, "no_ai_score": 1,
                        "not_evaluated": 1, "similar_pairs": 1, "checks": 1},
            "repositories": repos, "generated_at": datetime(2026, 12, 10, tzinfo=timezone.utc)}


def _text(path):
    """Rough text of a reportlab PDF (its content streams are zlib-compressed)."""
    raw = open(path, "rb").read()
    out = []
    for body in re.findall(rb"stream\r?\n(.*?)endstream", raw, re.S):
        body = body.strip(b"\r\n")
        if body.endswith(b"~>"):  # reportlab encodes streams as ASCII85 over Flate
            body = base64.a85decode(body[:-2].replace(b"\n", b"").replace(b"\r", b""))
        try:
            out.append(zlib.decompress(body).decode("latin-1"))
        except zlib.error:
            pass
    return "".join(out)


def test_session_pdf_builds_with_hostile_text_and_says_what_matters(tmp_path):
    repos = [_repo(), _repo(id="r2", roll="711724UAD999", mark=None, band=None, label="No AI score", provisional=False,
                            groups=[], checks=[], similar=[], not_scored_count=0, review_status=None),
             _repo(id="r3", roll="711724UAD000", status="Failed", error="Clone failed: <timeout>", mark=None, groups=[],
                   label="Failed", provisional=False, checks=[], similar=[])]
    path = pdf_gen._build(str(tmp_path / "s.pdf"), pdf_gen.session_story(_data(repos), pdf_gen._styles()), "Batch")
    text = _text(path)
    for phrase in ("Before you share these marks", "provisional", "Assignment setup", "Changed in review",
                   "Not scored", "stdio.h", "Similar submissions", "AI: 2", "left out of the average"):
        assert phrase in text, phrase


def test_session_without_setup_says_so(tmp_path):
    data = _data([_repo()])
    data["session"]["setup"] = []
    path = pdf_gen._build(str(tmp_path / "s.pdf"), pdf_gen.session_story(data, pdf_gen._styles()), "x")
    assert "No assignment setup recorded" in _text(path)


def test_marks_sheet_flags_marks_that_may_change(monkeypatch):
    from openpyxl import load_workbook
    from services import marks_export
    final = _repo(id="r2", roll="711724UAD001", mark=15.2, provisional=False, review_status="reviewed", not_scored_count=0,
                  label="Reviewed", checks=[])
    failed = _repo(id="r3", roll="711724UAD002", status="Failed", error="Clone failed", mark=None, provisional=False,
                   review_status=None, not_scored_count=0, label="Failed", checks=[])
    monkeypatch.setattr(marks_export, "collect", lambda sid: _data([_repo(), final, failed]))
    ws = load_workbook(marks_export.marks_workbook("s")).active
    rows = {r[0]: r for r in ws.iter_rows(min_row=5, values_only=True) if r[0]}
    assert ws["A1"].value == "Batch <A> & B" and [c.value for c in ws[4]][:4] == ["Roll number", "Repository", "Mark (out of 20)", "Final?"]
    assert rows["711724UAD149"][2:4] == (12.7, "No") and "Not reviewed yet" in rows["711724UAD149"][5]
    assert ws["A5"].fill.fgColor.rgb.endswith("FEF3C7")
    assert rows["711724UAD001"][2:4] == (15.2, "Yes") and not rows["711724UAD001"][5]
    assert rows["711724UAD002"][2] is None and rows["711724UAD002"][5] == "Clone failed"
