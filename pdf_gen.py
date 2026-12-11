"""PDF reports: one for a whole session, or one for a single repository.

The content comes from services/report_data.collect(), which applies the app's own rules
(one mark, one status, provisional marks, criteria the AI couldn't score, assignment checks).
This module only lays it out. Every piece of text from the database or the AI is escaped:
a remark that mentions <stdio.h> must print, not break the PDF.
"""

import os
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

INK, MUTED, RULE, SOFT = colors.HexColor("#1e293b"), colors.HexColor("#64748b"), colors.HexColor("#e2e8f0"), colors.HexColor("#f8fafc")
ACCENT, GREEN, AMBER, RED = colors.HexColor("#4338ca"), colors.HexColor("#047857"), colors.HexColor("#b45309"), colors.HexColor("#b91c1c")
AMBER_BG, RED_BG, BLUE_BG = colors.HexColor("#fef3c7"), colors.HexColor("#fee2e2"), colors.HexColor("#eef2ff")
NAVY, BLUE = colors.HexColor("#173A63"), colors.HexColor("#1F5D8B")
WIDTH = A4[0] - 2 * 18 * mm

STATUS_COLOR = {
    "Strong": GREEN, "Reviewed": GREEN, "On track": INK, "Borderline": AMBER, "Needs review": AMBER,
    "Review started": ACCENT, "At risk": RED, "Failed": RED, "Needs re-evaluation": RED, "Evaluating": ACCENT,
}


def _styles():
    base = dict(fontName="Helvetica", fontSize=11, leading=15.5, textColor=INK)
    return {
        "title": ParagraphStyle("title", **{**base, "fontName": "Helvetica-Bold", "fontSize": 22, "leading": 27, "textColor": NAVY}),
        "h2": ParagraphStyle("h2", **{**base, "fontName": "Helvetica-Bold", "fontSize": 15, "leading": 19, "spaceBefore": 14,
                                       "spaceAfter": 7, "textColor": NAVY}),
        "h3": ParagraphStyle("h3", **{**base, "fontName": "Helvetica-Bold", "fontSize": 12.5, "leading": 16, "spaceBefore": 10,
                                       "spaceAfter": 5, "textColor": BLUE}),
        "body": ParagraphStyle("body", **base),
        "small": ParagraphStyle("small", **{**base, "fontSize": 9.5, "leading": 13, "textColor": MUTED}),
        "cell": ParagraphStyle("cell", **{**base, "fontSize": 10.5, "leading": 14.5}),
        "cellr": ParagraphStyle("cellr", **{**base, "fontSize": 10.5, "leading": 14.5, "alignment": TA_RIGHT}),
        "head": ParagraphStyle("head", **{**base, "fontName": "Helvetica-Bold", "fontSize": 9.5, "leading": 12.5, "textColor": colors.white}),
        "mark": ParagraphStyle("mark", **{**base, "fontName": "Helvetica-Bold", "fontSize": 30, "leading": 34, "textColor": NAVY}),
        "fig": ParagraphStyle("fig", **{**base, "fontName": "Helvetica-Bold", "fontSize": 17, "leading": 21, "textColor": NAVY}),
    }


def esc(value):
    return escape(str(value if value is not None else ""))


def num(value, digits=1):
    if value is None:
        return "-"
    value = float(value)
    return f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"


def when(value):
    if not value:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value
    return value.strftime("%d %b %Y, %H:%M UTC") if value.tzinfo else value.strftime("%d %b %Y, %H:%M")


def status_text(label, provisional=False):
    color = STATUS_COLOR.get(label, MUTED)
    text = f'<font color="{color.hexval()}"><b>{esc(label)}</b></font>'
    return text + (' <font color="#b45309">(provisional)</font>' if provisional else "")


def _table(rows, widths, header=True, zebra=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("LINEBELOW", (0, 0), (-1, 0), 0.8, NAVY)]
    if zebra:
        style += [("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, SOFT])]
    t.setStyle(TableStyle(style))
    return t


def _box(paragraphs, background, border):
    t = Table([[p] for p in paragraphs], colWidths=[WIDTH])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), background), ("BOX", (0, 0), (-1, -1), 0.6, border),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (0, 0), 7), ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
        ("TOPPADDING", (0, 1), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -2), 1),
    ]))
    return t


def _setup_line(session, s):
    if session["setup"]:
        return Paragraph("<b>Assignment setup:</b> " + esc(" · ".join(session["setup"])) +
                         (f" · Deadline {esc(when(session['settings'].get('deadline')))}" if session["settings"].get("deadline") else ""), s["body"])
    return Paragraph('<font color="#b45309"><b>No assignment setup recorded.</b></font> The evaluator guessed whether this was '
                     "individual or team work and had no AI-tools policy.", s["body"])


# ── One repository ─────────────────────────────────────────────────────────────────────

def repository_story(repo, data, s):
    session = data["session"]
    out = [Paragraph(esc(repo["roll"] or "Unnamed repository"), s["title"]), Spacer(1, 3)]
    meta = [esc(repo["url"])]
    meta.append("Session: " + esc(session["name"]))
    if repo["rubric"]:
        rubric = f'{repo["rubric"]["name"]} v{repo["rubric"]["version"]}' if repo["rubric"].get("version") else repo["rubric"]["name"]
        meta.append("Rubric: " + esc(rubric))
    if repo["evaluated_at"]:
        meta.append("Evaluated " + esc(when(repo["evaluated_at"])))
    out += [Paragraph("<br/>".join(meta), s["small"]), Spacer(1, 10)]

    # The mark, as the app shows it.
    if repo["mark"] is not None:
        sub = f'{num(repo["points"])} of {num(repo["max_points"])} rubric points' + (
            "" if repo["rubric_mismatch"] else f' · {esc(repo["band"])}')
        mark = Table([[Paragraph(f'{num(repo["mark"])}<font size="15" color="#64748b"> / 20</font>', s["mark"]),
                       [Paragraph("Status: " + status_text(repo["label"], repo["provisional"]), s["body"]),
                        Paragraph(sub, s["small"])]]], colWidths=[52 * mm, WIDTH - 52 * mm])
        mark.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
        out.append(mark)
    else:
        out.append(Paragraph("Status: " + status_text(repo["label"]), s["body"]))
    out.append(Spacer(1, 8))

    notes = []
    if repo["status"] == "Failed":
        notes.append((RED_BG, RED, "The evaluation failed", repo["error"] or "The AI evaluation stopped before it finished."))
    elif repo["status"] in ("Pending", "Evaluating"):
        notes.append((BLUE_BG, ACCENT, "Not evaluated yet", "There is no mark for this repository yet."))
    elif repo["mark"] is None:
        notes.append((BLUE_BG, ACCENT, "No AI score", "This repository was imported without an AI evaluation, so there is no mark."))
    if repo["rubric_mismatch"]:
        notes.append((RED_BG, RED, "Scored with another rubric",
                      "These scores use criteria from a different rubric than the one recorded, so the mark can't be relied on. Re-evaluate before using it."))
    if repo["provisional"]:
        reasons = []
        if repo["review_status"] in ("pending", "in_review"):
            reasons.append("It hasn't been reviewed yet: the AI was unsure about some criteria, or an assignment check needs a look.")
        if repo["not_scored_count"]:
            n = repo["not_scored_count"]
            reasons.append(f"{n} criteri{'on' if n == 1 else 'a'} the AI couldn't score count{'s' if n == 1 else ''} as 0 until an instructor scores {'it' if n == 1 else 'them'}.")
        notes.append((AMBER_BG, AMBER, "This mark may still change", " ".join(reasons)))
    for bg, border, title, text in notes:
        out += [_box([Paragraph(f"<b>{esc(title)}</b>", s["body"]), Paragraph(esc(text), s["cell"])], bg, border), Spacer(1, 6)]

    if repo["checks"]:
        out.append(Paragraph("Assignment checks", s["h2"]))
        rows = [[Paragraph("<b>Check</b>", s["head"]), Paragraph("<b>Details</b>", s["head"])]]
        for c in repo["checks"]:
            flag = '<font color="#b45309">To look at: </font>' if c.get("level") == "review" else ""
            rows.append([Paragraph(flag + "<b>" + esc(c.get("title")) + "</b>", s["cell"]), Paragraph(esc(c.get("detail")), s["cell"])])
        out += [_table(rows, [WIDTH * 0.42, WIDTH * 0.58]),
                Paragraph("From the session's assignment setup. Checks don't change the mark.", s["small"])]

    if repo["summary"]:
        out += [Paragraph("AI summary", s["h2"]), Paragraph(esc(repo["summary"]), s["body"])]

    if repo["groups"]:
        out.append(Paragraph("Scores by rubric criterion", s["h2"]))
        for g in repo["groups"]:
            block = [Paragraph(f'{esc(g["name"])} <font color="#64748b">{num(g["score"])} / {num(g["max"])}</font>', s["h3"])]
            rows = [[Paragraph("<b>Criterion</b>", s["head"]), Paragraph("<b>Score</b>", s["head"]), Paragraph("<b>Notes</b>", s["head"])]]
            for c in g["rows"]:
                if c["not_scored"]:
                    score = '<font color="#b45309">Not scored</font>'
                    note = f"The AI couldn't score this, so it counts as 0 of {num(c['max'])} until an instructor scores it."
                    note = esc(note)
                else:
                    score = f'<b>{num(c["score"])}</b> / {num(c["max"])}'
                    note = esc(c["remarks"])
                    if c["changed"]:
                        score += f'<br/><font color="#64748b">AI: {num(c["ai_score"]) if c["ai_score"] is not None else "not scored"}</font>'
                        who = f' by {esc(c["reviewer"])}' if c["reviewer"] else ""
                        note = f'<font color="#4338ca"><b>Changed in review{who}:</b> {esc(c["reason"]) or "no reason given"}</font>' + (
                            "<br/>" + note if note else "")
                    elif c["reviewed_at"]:
                        note = '<font color="#047857">Checked in review.</font> ' + note
                rows.append([Paragraph(esc(c["name"]), s["cell"]), Paragraph(score, s["cell"]), Paragraph(note, s["cell"])])
            block.append(_table(rows, [WIDTH * 0.26, WIDTH * 0.16, WIDTH * 0.58]))
            # Short categories stay on one page with their heading; long ones may split.
            out.append(KeepTogether(block)) if len(g["rows"]) <= 8 else out.extend(block)

    if repo["strengths"] or repo["weaknesses"]:
        out.append(CondPageBreak(40 * mm))
        for title, items in (("Strengths", repo["strengths"]), ("To improve", repo["weaknesses"])):
            if items:
                out.append(Paragraph(title, s["h3"]))
                for item in items:
                    out.append(Paragraph(f'<b>{esc(humanize_area(item.get("area")))}.</b> {esc(item.get("description"))}', s["cell"]))
                    out.append(Spacer(1, 2))

    out.append(Paragraph("Similar submissions", s["h2"]))
    if repo["similar"]:
        rows = [[Paragraph("<b>Roll number</b>", s["head"]), Paragraph("<b>Similarity</b>", s["head"])]]
        rows += [[Paragraph(esc(m["roll"]), s["cell"]), Paragraph(f'{m["similarity"]:.0%}', s["cell"])] for m in repo["similar"]]
        out += [_table(rows, [WIDTH * 0.5, WIDTH * 0.5]),
                Paragraph("Similar code is a reason to look, not proof of copying.", s["small"])]
    else:
        out.append(Paragraph("No other submission in this session is 80% similar or more.", s["body"]))
    return out


def humanize_area(text):
    text = str(text or "").replace("_", " ").strip()
    return text[:1].upper() + text[1:]


# ── Whole session ──────────────────────────────────────────────────────────────────────

def session_story(data, s):
    session, x = data["session"], data["summary"]
    rubric = session["rubric"]
    out = [Paragraph(esc(session["name"]), s["title"]), Spacer(1, 3)]
    out.append(Paragraph(" · ".join(filter(None, [
        "Rubric: " + esc(rubric["name"]) + (f' v{esc(rubric["version"])}' if rubric.get("version") else ""),
        "Marks out of 20", "Generated " + esc(when(data["generated_at"]))])), s["small"]))
    if session["description"]:
        out.append(Paragraph(esc(session["description"]), s["small"]))
    out += [Spacer(1, 6), _setup_line(session, s), Spacer(1, 10)]

    cautions = []
    if x["provisional"]:
        cautions.append(f'{x["provisional"]} mark{"s are" if x["provisional"] != 1 else " is"} provisional: '
                        "not reviewed yet, or with criteria the AI couldn't score.")
    if x["mismatch"]:
        cautions.append(f'{x["mismatch"]} result{"s were" if x["mismatch"] != 1 else " was"} scored with another rubric; re-evaluate before using.')
    if x["not_evaluated"]:
        cautions.append(f'{x["not_evaluated"]} repositor{"ies have" if x["not_evaluated"] != 1 else "y has"} no mark yet (not evaluated, running or failed).')
    if x["no_ai_score"]:
        cautions.append(f'{x["no_ai_score"]} imported record{"s have" if x["no_ai_score"] != 1 else " has"} no AI score and '
                        f'{"are" if x["no_ai_score"] != 1 else "is"} left out of the average.')
    if cautions:
        out += [_box([Paragraph("<b>Before you share these marks</b>", s["body"])] +
                     [Paragraph("• " + esc(c), s["cell"]) for c in cautions], AMBER_BG, AMBER), Spacer(1, 10)]

    figures = [
        ("Repositories", str(x["total"]), f'{x["scored"]} with an AI mark'),
        ("Class average", f'{num(x["average"])} / 20' if x["average"] is not None else "-",
         f'from {x["scored"]} AI mark{"s" if x["scored"] != 1 else ""}' if x["scored"] else "no AI marks yet"),
        ("Range", f'{num(x["lowest"])} to {num(x["highest"])}' if x["scored"] else "-", "lowest to highest"),
        ("Reviewed", f'{x["reviewed"]} of {x["reviewed"] + x["awaiting_review"]}',
         f'{x["awaiting_review"]} still to review' if x["awaiting_review"] else "nothing waiting"),
    ]
    cells = [[Paragraph(esc(k), s["small"]), Paragraph(v, s["fig"]), Paragraph(esc(sub), s["small"])] for k, v, sub in figures]
    fig = Table([cells], colWidths=[WIDTH / 4] * 4)
    fig.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, RULE), ("LINEBEFORE", (1, 0), (-1, -1), 0.6, RULE),
                             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                             ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    out += [fig, Spacer(1, 4)]
    extra = []
    if x["similar_pairs"]:
        extra.append(f'{x["similar_pairs"]} pair{"s" if x["similar_pairs"] != 1 else ""} of submissions are 80% similar or more.')
    if x["checks"]:
        extra.append(f'{x["checks"]} assignment check{"s" if x["checks"] != 1 else ""} need a look.')
    if extra:
        out.append(Paragraph(esc(" ".join(extra)), s["small"]))

    out.append(Paragraph("Marks", s["h2"]))
    rows = [[Paragraph("<b>Roll number</b>", s["head"]), Paragraph("<b>Mark</b>", s["head"]),
             Paragraph("<b>Status</b>", s["head"]), Paragraph("<b>Commits</b>", s["head"]), Paragraph("<b>Notes</b>", s["head"])]]
    for r in data["repositories"]:
        notes = [c.get("title", "") for c in r["checks"] if c.get("level") == "review"]
        if r["not_scored_count"]:
            notes.append(f'{r["not_scored_count"]} not scored by the AI')
        if r["similar"]:
            notes.append(f'{r["similar"][0]["similarity"]:.0%} similar to {r["similar"][0]["roll"]}')
        if r["status"] == "Failed" and r["error"]:
            notes.append(r["error"][:90])
        rows.append([
            Paragraph(esc(r["roll"]), s["cell"]),
            Paragraph(f'<b>{num(r["mark"])}</b>' if r["mark"] is not None else '<font color="#64748b">-</font>', s["cellr"]),
            Paragraph(status_text(r["label"], r["provisional"]), s["cell"]),
            Paragraph(str(r["commits"]) if r["commits"] else "-", s["cellr"]),
            Paragraph(esc("; ".join(notes)), s["cell"]),
        ])
    out += [_table(rows, [WIDTH * 0.19, WIDTH * 0.1, WIDTH * 0.27, WIDTH * 0.14, WIDTH * 0.3]),
            Paragraph("Marks include scores changed in review. A provisional mark can still change.", s["small"])]

    for r in data["repositories"]:
        if r["groups"] or r["status"] == "Failed":
            out += [PageBreak()] + repository_story(r, data, s)
    return out


def _build(path, story, footer):
    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, footer)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=footer, author="Repository Evaluation")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return path


def generate_pdf(session_id: str, output_dir: str) -> str:
    """The session report: summary and marks table, then a section per evaluated repository."""
    from services.report_data import collect
    data = collect(session_id)
    if not data["repositories"]:
        raise ValueError("This session has no repositories to report.")
    path = os.path.join(output_dir, "session-report.pdf")
    return _build(path, session_story(data, _styles()), f'{data["session"]["name"]} · Evaluation report')


def generate_repository_pdf(session_id: str, repository_id: str, output_dir: str) -> str:
    """One repository's report, built on its own (not cut out of the session report)."""
    from services.report_data import collect
    data = collect(session_id, repository_ids=[repository_id])
    repo = next((r for r in data["repositories"] if r["id"] == str(repository_id)), None)
    if repo is None:
        raise LookupError("Repository not found.")
    if not repo["groups"] and repo["status"] != "Failed":
        raise ValueError("This repository has no AI evaluation to report yet. Evaluate it first.")
    path = os.path.join(output_dir, "repository-report.pdf")
    return _build(path, repository_story(repo, data, _styles()), f'{data["session"]["name"]} · {repo["roll"]}')


if __name__ == "__main__":
    import argparse
    import sys
    parser = argparse.ArgumentParser(description="Write a session's PDF report to the current folder.")
    parser.add_argument("--session-id", required=True)
    try:
        print(generate_pdf(parser.parse_args().session_id, os.getcwd()))
    except Exception as e:
        print(f"PDF generation failed: {e}", file=sys.stderr)
        sys.exit(1)
