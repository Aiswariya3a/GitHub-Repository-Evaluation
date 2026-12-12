"""Bulk repository import from the Excel template or a CSV."""

import io

import pytest
from openpyxl import Workbook, load_workbook

from services.repository_import import normalize_github_url, parse_upload, template_bytes


@pytest.mark.parametrize("raw,url", [
    ("https://github.com/Owner/Repo", "https://github.com/Owner/Repo"),
    ("github.com/owner/repo.git", "https://github.com/owner/repo"),
    ("http://www.github.com/owner/my.repo/", "https://github.com/owner/my.repo"),
    ("https://github.com/owner/repo?tab=readme", "https://github.com/owner/repo"),
    ("https://gitlab.com/owner/repo", None), ("https://github.com/owner", None), ("", None),
])
def test_normalize_github_url(raw, url):
    assert normalize_github_url(raw) == url


def _xlsx(rows):
    book = Workbook(); sheet = book.active
    for r in rows: sheet.append(r)
    out = io.BytesIO(); book.save(out); return out.getvalue()


def test_template_has_headers_examples_and_instructions():
    book = load_workbook(io.BytesIO(template_bytes()))
    sheet = book["Repositories"]
    assert [c.value for c in sheet[1]] == ["Roll number", "GitHub repository URL"]
    assert normalize_github_url(sheet["B2"].value)
    assert "How to fill this in" in book.sheetnames


def test_filled_template_round_trips():
    rows = parse_upload("class.xlsx", _xlsx([["Roll number", "GitHub repository URL"], ["A1", "github.com/a/one"], ["A2", "https://github.com/b/two.git"]]), [])
    assert [(r["roll_number"], r["repo_url"], r["error"]) for r in rows] == [
        ("A1", "https://github.com/a/one", None), ("A2", "https://github.com/b/two", None)]


def test_problem_rows_are_explained_not_dropped():
    existing = [{"roll_number": "OLD", "repo_url": "https://github.com/x/old"}]
    rows = parse_upload("c.xlsx", _xlsx([
        ["Repo URL", "Roll No"],  # different header wording and column order
        ["https://github.com/a/ok", "R1"],
        ["https://github.com/a/ok", "R2"],
        ["not a url", "R3"],
        ["https://github.com/x/old", "R4"],
        ["https://github.com/a/new", "old"],
        ["https://github.com/a/nr", ""],
        [None, None],
    ]), existing)
    errors = {r["roll_number"] or r["repo_url"]: r["error"] for r in rows}
    assert errors["R1"] is None
    assert "row 2" in errors["R2"]
    assert "Not a GitHub" in errors["R3"]
    assert "already in the session" in errors["R4"]
    assert "roll number is already" in errors["old"]
    assert "Roll number is missing" in errors["https://github.com/a/nr"]
    assert len(rows) == 6  # the blank row is ignored


def test_csv_and_headerless_sheets_work():
    rows = parse_upload("c.csv", "\ufeffR1,https://github.com/a/b\nR2,https://github.com/a/c\n".encode(), [])
    assert [r["roll_number"] for r in rows] == ["R1", "R2"] and not any(r["error"] for r in rows)


@pytest.mark.parametrize("name,data,message", [
    ("c.xls", b"x", "Old .xls"), ("c.pdf", b"x", ".xlsx"), ("c.xlsx", b"", "empty"),
    ("c.xlsx", b"not a zip", "could not be opened"),
    ("c.csv", b"Name,Email\nA,b@c\n", "Roll number"),
])
def test_unreadable_files_get_a_clear_reason(name, data, message):
    with pytest.raises(ValueError, match=message):
        parse_upload(name, data, [])
