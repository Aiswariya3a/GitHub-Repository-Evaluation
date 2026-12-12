"""Bulk repository import: the Excel template, and reading a filled-in .xlsx or .csv into checked rows."""

import csv
import io
import re

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

MAX_ROWS = 500
MAX_BYTES = 5 * 1024 * 1024
ROLL_HEADERS = {"roll number", "roll no", "roll", "roll_number", "register number", "reg no", "student id"}
URL_HEADERS = {"github repository url", "repository url", "repo url", "github url", "repository", "repo", "repo_url", "url", "github"}
_GITHUB = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?(?:[?#].*)?$")


def normalize_github_url(value):
    """https://github.com/owner/repo for any common way of writing it, else None."""
    match = _GITHUB.match(str(value or "").strip())
    return f"https://github.com/{match.group(1)}/{match.group(2)}" if match else None


def template_bytes():
    book = Workbook()
    sheet = book.active
    sheet.title = "Repositories"
    sheet.append(["Roll number", "GitHub repository URL"])
    sheet.append(["711725UAD001", "https://github.com/student-one/project-name"])
    sheet.append(["711725UAD002", "https://github.com/student-two/project-name"])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
        cell.alignment = Alignment(vertical="center")
    for row in sheet.iter_rows(min_row=2, max_row=3):
        for cell in row:
            cell.font = Font(italic=True, color="64748B")
    sheet.column_dimensions["A"].width = 22
    sheet.column_dimensions["B"].width = 60
    sheet.row_dimensions[1].height = 22
    sheet.freeze_panes = "A2"
    check = DataValidation(type="custom", formula1='=OR(B2="",ISNUMBER(SEARCH("github.com/",B2)))', allow_blank=True,
                           showErrorMessage=True, errorTitle="Not a GitHub URL",
                           error="Enter a GitHub repository URL, for example https://github.com/owner/repository")
    sheet.add_data_validation(check)
    check.add(f"B2:B{MAX_ROWS + 1}")

    help_sheet = book.create_sheet("How to fill this in")
    for line in [
        ["How to fill in the Repositories sheet"],
        [],
        ["1.", "Replace the two grey example rows with your students. One row per repository."],
        ["2.", "Roll number: the student's roll or register number. It names the repository in the session."],
        ["3.", "GitHub repository URL: the repository's address, e.g. https://github.com/owner/repository."],
        ["4.", "Keep the header row. Leave no blank rows in between."],
        ["5.", f"Up to {MAX_ROWS} repositories per file. Save as .xlsx (or .csv) and upload it in Add repository."],
        [],
        ["You will see every row before anything is added; rows with problems are listed with the reason and skipped."],
    ]:
        help_sheet.append(line)
    help_sheet["A1"].font = Font(bold=True, size=13)
    help_sheet.column_dimensions["A"].width = 6
    help_sheet.column_dimensions["B"].width = 100
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _rows_from_xlsx(data):
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("This file could not be opened as an Excel workbook. Save it as .xlsx and try again.") from exc
    sheet = book["Repositories"] if "Repositories" in book.sheetnames else book.worksheets[0]
    return [["" if v is None else str(v).strip() for v in row] for row in sheet.iter_rows(values_only=True)]


def _rows_from_csv(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))]


def parse_upload(filename, data, existing):
    """Read an uploaded sheet into rows, each with the reason it can't be added (or None).

    existing: dicts with roll_number and repo_url already in the session.
    """
    if not data:
        raise ValueError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ValueError("The file is larger than 5 MB. Split it into smaller files.")
    name = (filename or "").lower()
    if name.endswith((".xlsx", ".xlsm")):
        rows = _rows_from_xlsx(data)
    elif name.endswith(".csv"):
        rows = _rows_from_csv(data)
    elif name.endswith(".xls"):
        raise ValueError("Old .xls files aren't supported. In Excel, use Save As › Excel Workbook (.xlsx).")
    else:
        raise ValueError("Upload an Excel file (.xlsx) or a .csv file.")
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        raise ValueError("The file has no rows.")

    header = [c.lower().strip() for c in rows[0]]
    roll_col = next((i for i, h in enumerate(header) if h in ROLL_HEADERS), None)
    url_col = next((i for i, h in enumerate(header) if h in URL_HEADERS), None)
    first_data = 1
    if roll_col is None or url_col is None:
        # No recognised header: accept a two-column sheet of roll number then URL.
        if len(rows[0]) >= 2 and normalize_github_url(rows[0][1]):
            roll_col, url_col, first_data = 0, 1, 0
        else:
            raise ValueError("Couldn’t find the “Roll number” and “GitHub repository URL” columns. Download the template and copy your rows into it.")
    body = rows[first_data:]
    if len(body) > MAX_ROWS:
        raise ValueError(f"The file has {len(body)} rows; the limit is {MAX_ROWS}. Split it into smaller files.")

    taken_urls = {normalize_github_url(r.get("repo_url")) or r.get("repo_url") for r in existing}
    taken_rolls = {str(r.get("roll_number", "")).strip().lower() for r in existing}
    seen_urls, seen_rolls, result = {}, {}, []
    for offset, row in enumerate(body):
        line = offset + first_data + 1
        roll = row[roll_col].strip() if roll_col < len(row) else ""
        raw_url = row[url_col].strip() if url_col < len(row) else ""
        url = normalize_github_url(raw_url)
        if not roll and not raw_url:
            continue
        problem = None
        if not roll:
            problem = "Roll number is missing."
        elif not raw_url:
            problem = "GitHub repository URL is missing."
        elif not url:
            problem = "Not a GitHub repository URL (expected https://github.com/owner/repository)."
        elif url in taken_urls:
            problem = "This repository is already in the session."
        elif roll.lower() in taken_rolls:
            problem = "This roll number is already in the session."
        elif url in seen_urls:
            problem = f"Same repository as row {seen_urls[url]}."
        elif roll.lower() in seen_rolls:
            problem = f"Same roll number as row {seen_rolls[roll.lower()]}."
        if not problem:
            seen_urls[url] = line
            seen_rolls[roll.lower()] = line
        result.append({"row": line, "roll_number": roll, "repo_url": url or raw_url, "error": problem})
    if not result:
        raise ValueError("The file has a header but no repositories under it.")
    return result
