"""Assignment setup for a session, and the checks it implies for each repository.

The evaluator used to assume things the instructor never said: that a repository with one
contributor was meant to be solo work, that branches and pull requests were expected, that
everything in the repository was the student's own (no starter code), that the latest commit
is the submission, that the default branch holds it, and nothing at all about AI tools.
These settings make each of those explicit. They are told to the AI scorer, and the checks
below flag a repository for the instructor's review; they never change a score by themselves.
"""

import os
import re
from datetime import datetime, timezone

from services.repository_import import normalize_github_url

WORK_MODES = {"individual": "Individual", "team": "Team"}
AI_POLICIES = {
    "not_allowed": "AI tools not allowed",
    "disclose": "AI allowed if disclosed",
    "allowed": "AI tools allowed",
}
_BRANCH = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
AI_TOOL_FILES = (
    ".cursorrules", ".cursor", "CLAUDE.md", ".claude", "AGENTS.md", ".windsurfrules", ".aider.conf.yml",
    ".aider.chat.history.md", ".github/copilot-instructions.md", ".continue", ".codeium", "GEMINI.md",
)
AI_TRAILER = re.compile(
    r"(co-authored-by:[^\n]*(copilot|claude|anthropic|chatgpt|openai|gemini|cursor|codeium|devin|aider|windsurf))"
    r"|generated (with|by) \[?(claude|copilot|chatgpt|cursor|aider|gemini)", re.I)
DISCLOSURE_FILE = re.compile(r"(^|/)(ai[-_ ]?(usage|use|disclosure|statement|declaration|log)|use[-_ ]of[-_ ]ai)[^/]*$", re.I)
DISCLOSURE_TEXT = re.compile(r"(^|\n)\s*#+\s*[^\n]*\b(AI|artificial intelligence|LLM|ChatGPT|Copilot|Claude|Gemini)\b[^\n]*"
                             r"|\b(used|use of|with the help of|assisted by)\s+(chatgpt|copilot|claude|gemini|an? (ai|llm))", re.I)


def normalize(payload):
    """Validated settings from a form; raises ValueError naming the field to fix."""
    payload = payload or {}
    work_mode = payload.get("work_mode") or None
    if work_mode not in WORK_MODES:
        raise ValueError("Choose whether this is individual or team work.")
    team_size = None
    if work_mode == "team" and payload.get("team_size") not in (None, ""):
        try:
            team_size = int(payload["team_size"])
        except (TypeError, ValueError):
            raise ValueError("Team size must be a whole number.")
        if not 2 <= team_size <= 20:
            raise ValueError("Team size must be between 2 and 20.")
    ai_policy = payload.get("ai_policy") or None
    if ai_policy not in AI_POLICIES:
        raise ValueError("Choose the AI-tools policy for this assignment.")
    starter = str(payload.get("starter_repo_url") or "").strip()
    if starter:
        starter = normalize_github_url(starter)
        if not starter:
            raise ValueError("The starter code must be a GitHub repository URL.")
    deadline = str(payload.get("deadline") or "").strip()
    if deadline:
        try:
            parsed = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("The deadline is not a valid date and time.")
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        deadline = parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    branch = str(payload.get("branch") or "").strip()
    if branch and (not _BRANCH.match(branch) or ".." in branch or branch.startswith(("-", "/"))):
        raise ValueError("The branch name has characters Git doesn't allow.")
    git_workflow = payload.get("git_workflow")
    if git_workflow is None:
        git_workflow = work_mode == "team"
    return {
        "work_mode": work_mode, "team_size": team_size, "ai_policy": ai_policy,
        "git_workflow": bool(git_workflow), "starter_repo_url": starter or None,
        "deadline": deadline or None, "branch": branch or None,
    }


def configured(settings):
    return bool(settings and settings.get("work_mode") and settings.get("ai_policy"))


def deadline_of(settings):
    value = (settings or {}).get("deadline")
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def prompt_context(settings):
    """What the AI scorer must know about the assignment, as plain sentences ('' when not set up)."""
    if not configured(settings):
        return ""
    lines = []
    if settings["work_mode"] == "individual":
        lines.append("This is an INDIVIDUAL assignment: one student is expected to do all the work. "
                     "A single contributor is correct, not a weakness. Do not reward or penalise teamwork.")
    else:
        size = f" of {settings['team_size']} students" if settings.get("team_size") else ""
        lines.append(f"This is a TEAM assignment{size}. Every member is expected to contribute; "
                     "contributions concentrated in one person are a weakness for collaboration criteria.")
    if settings.get("git_workflow"):
        lines.append("Branches and pull requests were expected; judge git practice on their use.")
    else:
        lines.append("Branches and pull requests were NOT required. Working on a single branch is fine: "
                     "judge git practice only on commit messages and steady, incremental progress.")
    if settings.get("starter_repo_url"):
        lines.append("Students started from provided starter code. Files unchanged from the starter have been "
                     "removed from the evidence; credit only what the student added or changed.")
    if settings.get("deadline"):
        lines.append("You are seeing the repository as it was at the deadline; later work is excluded.")
    policy = settings["ai_policy"]
    if policy == "not_allowed":
        lines.append("AI tools were not allowed. Do not change any score for suspected AI use; "
                     "the instructor reviews that separately.")
    elif policy == "disclose":
        lines.append("AI tools were allowed if the student disclosed how they were used. "
                     "Score the work itself; the instructor checks the disclosure.")
    else:
        lines.append("AI tools were allowed. Score the result and the understanding the student shows "
                     "(commit history, explanations, tests), not whether AI was used.")
    return "Assignment context:\n- " + "\n- ".join(lines)


def summary(settings):
    """Short labels for the session header, e.g. ['Team of 3', 'AI allowed if disclosed', ...]."""
    if not configured(settings):
        return []
    parts = ["Individual" if settings["work_mode"] == "individual"
             else (f"Team of {settings['team_size']}" if settings.get("team_size") else "Team")]
    parts.append(AI_POLICIES[settings["ai_policy"]])
    parts.append("Branches and PRs expected" if settings.get("git_workflow") else "Single branch is fine")
    if settings.get("starter_repo_url"):
        parts.append("Starter code excluded")
    if settings.get("branch"):
        parts.append(f"Branch {settings['branch']}")
    return parts


# ── Evidence gathered from the clone during ingestion ──────────────────────────────────────

def scan_clone(clone_path):
    """AI-tool config files and an AI-use disclosure in a cloned repository."""
    found, disclosure = [], None
    if not clone_path or not os.path.isdir(clone_path):
        return {"ai_tool_files": found, "ai_disclosure": disclosure}
    for name in AI_TOOL_FILES:
        if os.path.exists(os.path.join(clone_path, *name.split("/"))):
            found.append(name)
    for root, dirs, files in os.walk(clone_path):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "venv", ".venv", "__pycache__")]
        rel_root = os.path.relpath(root, clone_path).replace("\\", "/")
        if rel_root.count("/") > 2:
            continue
        for name in files:
            rel = name if rel_root == "." else f"{rel_root}/{name}"
            if DISCLOSURE_FILE.search(rel.rsplit(".", 1)[0]):
                disclosure = rel
                break
        if disclosure:
            break
    if not disclosure:
        for name in os.listdir(clone_path):
            if name.lower().startswith("readme"):
                try:
                    with open(os.path.join(clone_path, name), encoding="utf-8", errors="replace") as f:
                        if DISCLOSURE_TEXT.search(f.read(200_000)):
                            disclosure = f"{name} (AI section)"
                except OSError:
                    pass
    return {"ai_tool_files": found, "ai_disclosure": disclosure}


def _humans(contributors):
    return [c for c in contributors or [] if not str(c.get("login", "")).lower().endswith("[bot]")
            and str(c.get("type", "User")) != "Bot"]


def checks(settings, snapshot):
    """Things the instructor should look at, given the assignment setup.

    Each: {code, level ('review' sends the repository to the review queue, 'info' is shown only), title, detail}.
    """
    if not configured(settings):
        return []
    snapshot = snapshot or {}
    meta = snapshot.get("github_metadata") or {}
    signals = snapshot.get("assignment_signals") or {}
    out = []

    humans = _humans(meta.get("contributors"))
    names = ", ".join(c.get("login", "?") for c in humans[:6])
    if settings["work_mode"] == "individual" and len(humans) > 1:
        out.append({"code": "extra_contributors", "level": "review",
                    "title": f"{len(humans)} people committed to an individual assignment",
                    "detail": f"Contributors: {names}. Check whether the work is the student's own."})
    if settings["work_mode"] == "team":
        size = settings.get("team_size")
        if size and len(humans) < size:
            out.append({"code": "missing_members", "level": "review",
                        "title": f"Only {len(humans)} of {size} team members committed",
                        "detail": (f"Contributors: {names}. " if humans else "") +
                                  "Members who committed under an unlinked email or not at all don't appear."})
        total = sum(int(c.get("contributions") or 0) for c in humans)
        low = [c.get("login", "?") for c in humans if total and int(c.get("contributions") or 0) / total < 0.10]
        if len(humans) > 1 and low:
            out.append({"code": "uneven_work", "level": "review",
                        "title": f"{len(low)} member{'s' if len(low) > 1 else ''} made under 10% of the commits",
                        "detail": ", ".join(low) + "."})

    if signals.get("deadline"):
        late = int(signals.get("late_commits") or 0)
        if signals.get("no_commit_before_deadline"):
            out.append({"code": "nothing_by_deadline", "level": "review",
                        "title": "Nothing was committed before the deadline",
                        "detail": "The latest version was evaluated instead, so the mark includes late work."})
        elif late:
            out.append({"code": "late_commits", "level": "info",
                        "title": f"{late} commit{'s' if late != 1 else ''} after the deadline not evaluated",
                        "detail": f"Evaluated the last commit before the deadline ({signals.get('evaluated_commit', '')[:7]})."})

    if settings.get("starter_repo_url"):
        unchanged = int(signals.get("starter_unchanged_files") or 0)
        if signals.get("starter_failed"):
            out.append({"code": "starter_failed", "level": "review",
                        "title": "Couldn't compare with the starter code",
                        "detail": "The starter repository couldn't be read, so starter files may have been credited."})
        elif signals.get("starter_no_changes"):
            out.append({"code": "starter_untouched", "level": "review",
                        "title": "No changes from the starter code",
                        "detail": "Every file matches the starter repository."})
        elif unchanged:
            out.append({"code": "starter_excluded", "level": "info",
                        "title": f"{unchanged} starter file{'s' if unchanged != 1 else ''} not credited",
                        "detail": "Files identical to the starter code were left out of the evidence."})

    if signals.get("branch_missing"):
        out.append({"code": "branch_missing", "level": "review",
                    "title": f"Branch “{settings.get('branch')}” not found",
                    "detail": "The default branch was evaluated instead."})

    ai_files = signals.get("ai_tool_files") or []
    ai_commits = int(signals.get("ai_coauthored_commits") or 0)
    evidence = []
    if ai_files:
        evidence.append("AI tool files: " + ", ".join(ai_files))
    if ai_commits:
        evidence.append(f"{ai_commits} commit{'s' if ai_commits != 1 else ''} credit an AI assistant")
    if settings["ai_policy"] == "not_allowed" and evidence:
        out.append({"code": "ai_signals", "level": "review", "title": "Signs of AI tools in a no-AI assignment",
                    "detail": "; ".join(evidence) + ". These are hints, not proof: check with the student."})
    elif settings["ai_policy"] == "disclose":
        if not signals.get("ai_disclosure"):
            out.append({"code": "no_disclosure", "level": "review", "title": "No AI-use disclosure found",
                        "detail": "Looked for an AI-usage file or an AI section in the README." +
                                  (" " + "; ".join(evidence) + "." if evidence else "")})
        else:
            out.append({"code": "disclosure", "level": "info", "title": "AI use disclosed",
                        "detail": f"See {signals['ai_disclosure']}."})
    return out
