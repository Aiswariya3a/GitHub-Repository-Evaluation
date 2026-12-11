"""The marks sheet: one row per student, the mark the app shows, and whether it can still change.

Built from report_data.collect(), so it agrees with the session page and the PDF report.
"""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from services.report_data import collect

HEAD = PatternFill("solid", fgColor="173A63")
AMBER = PatternFill("solid", fgColor="FEF3C7")


def _note(repo):
    notes = []
    if repo["rubric_mismatch"]:
        notes.append("Scored with another rubric: re-evaluate before using this mark")
    if repo["review_status"] in ("pending", "in_review"):
        notes.append("Not reviewed yet")
    if repo["not_scored_count"]:
        n = repo["not_scored_count"]
        notes.append(f"{n} criteri{'on' if n == 1 else 'a'} not scored by the AI (counted as 0)")
    if repo["status"] == "Failed":
        notes.append(repo["error"] or "Evaluation failed")
    elif repo["mark"] is None and repo["status"] == "Completed":
        notes.append("Imported without an AI score")
    notes += [c.get("title", "") for c in repo["checks"] if c.get("level") == "review"]
    return "; ".join(n for n in notes if n)


def marks_workbook(session_id):
    data = collect(session_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Marks"
    session = data["session"]
    ws.append([session["name"]])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Marks out of 20 · Rubric: {session['rubric']['name']}"])
    ws.append([])
    headers = ["Roll number", "Repository", "Mark (out of 20)", "Final?", "Status", "Notes"]
    ws.append(headers)
    for cell in ws[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEAD
    for repo in data["repositories"]:
        final = repo["mark"] is not None and not repo["provisional"] and not repo["rubric_mismatch"]
        ws.append([repo["roll"], repo["url"], round(repo["mark"], 2) if repo["mark"] is not None else None,
                   "Yes" if final else "No", repo["label"], _note(repo)])
        if repo["mark"] is not None and not final:
            for cell in ws[ws.max_row]:
                cell.fill = AMBER
    ws.append([])
    ws.append(["Rows in yellow may still change: they haven't been reviewed, or the AI couldn't score everything."])
    ws.freeze_panes = "A5"
    for i, width in enumerate([16, 46, 16, 9, 24, 70], start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in ws.iter_rows(min_row=5):
        row[5].alignment = Alignment(wrap_text=True, vertical="top")
    out = BytesIO()
    wb.save(out)
    out.seek(0)
    return out
