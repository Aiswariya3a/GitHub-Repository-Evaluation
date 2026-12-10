"""Assignment setup: what the evaluator is told instead of assuming, and the checks it produces."""

import os
import subprocess
from datetime import datetime, timezone

import pytest

from services import assignment_settings as a
from services.github_service import GitHubService

BASE = {"work_mode": "individual", "ai_policy": "allowed"}


def test_work_mode_and_ai_policy_are_required():
    with pytest.raises(ValueError, match="individual or team"):
        a.normalize({"ai_policy": "allowed"})
    with pytest.raises(ValueError, match="AI-tools policy"):
        a.normalize({"work_mode": "team"})


@pytest.mark.parametrize("extra,message", [
    ({"work_mode": "team", "team_size": 1}, "between 2 and 20"),
    ({"work_mode": "team", "team_size": "three"}, "whole number"),
    ({"starter_repo_url": "https://gitlab.com/x/y"}, "GitHub repository URL"),
    ({"deadline": "next friday"}, "valid date"),
    ({"branch": "../../etc"}, "Git doesn't allow"),
    ({"branch": "-upload-pack=x"}, "Git doesn't allow"),
])
def test_bad_values_are_refused_with_the_field_named(extra, message):
    with pytest.raises(ValueError, match=message):
        a.normalize({**BASE, **extra})


def test_normalize_cleans_values_and_defaults_workflow_from_work_mode():
    s = a.normalize({"work_mode": "team", "team_size": "3", "ai_policy": "disclose",
                     "starter_repo_url": "github.com/course/template.git", "deadline": "2026-08-01T18:30:00+05:30",
                     "branch": " submission "})
    assert s == {"work_mode": "team", "team_size": 3, "ai_policy": "disclose", "git_workflow": True,
                 "starter_repo_url": "https://github.com/course/template", "deadline": "2026-08-01T13:00:00Z",
                 "branch": "submission"}
    assert a.normalize(BASE)["git_workflow"] is False


def test_prompt_context_states_each_answer():
    individual = a.prompt_context(a.normalize(BASE))
    assert "INDIVIDUAL" in individual and "not a weakness" in individual and "NOT required" in individual
    team = a.prompt_context(a.normalize({"work_mode": "team", "team_size": 4, "ai_policy": "not_allowed"}))
    assert "TEAM assignment of 4" in team and "expected" in team and "Do not change any score" in team
    assert a.prompt_context({}) == ""  # sessions without a setup keep the old behaviour


def _snapshot(contributors=(), **signals):
    return {"github_metadata": {"contributors": [{"login": l, "contributions": n} for l, n in contributors]},
            "assignment_signals": signals}


def codes(settings, snap):
    return {c["code"]: c["level"] for c in a.checks(a.normalize(settings), snap)}


def test_individual_work_with_two_people_is_flagged_but_bots_are_ignored():
    snap = _snapshot([("student", 40), ("dependabot[bot]", 3)])
    assert "extra_contributors" not in codes(BASE, snap)
    snap = _snapshot([("student", 40), ("friend", 12)])
    assert codes(BASE, snap)["extra_contributors"] == "review"


def test_team_checks_missing_and_quiet_members():
    team = {"work_mode": "team", "team_size": 3, "ai_policy": "allowed"}
    got = codes(team, _snapshot([("a", 95), ("b", 5)]))
    assert got["missing_members"] == "review" and got["uneven_work"] == "review"
    assert codes(team, _snapshot([("a", 30), ("b", 30), ("c", 30)])) == {}


def test_deadline_checks():
    s = {**BASE, "deadline": "2026-08-01T00:00:00Z"}
    assert codes(s, _snapshot(deadline="x", late_commits=4, evaluated_commit="abc1234def"))["late_commits"] == "info"
    assert codes(s, _snapshot(deadline="x", no_commit_before_deadline=True))["nothing_by_deadline"] == "review"


def test_ai_policy_checks():
    hints = dict(ai_tool_files=[".cursorrules"], ai_coauthored_commits=2)
    assert codes({**BASE, "ai_policy": "not_allowed"}, _snapshot(**hints))["ai_signals"] == "review"
    assert codes({**BASE, "ai_policy": "allowed"}, _snapshot(**hints)) == {}
    assert codes({**BASE, "ai_policy": "disclose"}, _snapshot())["no_disclosure"] == "review"
    assert codes({**BASE, "ai_policy": "disclose"}, _snapshot(ai_disclosure="AI_USAGE.md"))["disclosure"] == "info"


def test_starter_code_checks():
    s = {**BASE, "starter_repo_url": "https://github.com/c/t"}
    assert codes(s, _snapshot(starter_unchanged_files=5))["starter_excluded"] == "info"
    assert codes(s, _snapshot(starter_no_changes=True))["starter_untouched"] == "review"
    assert codes(s, _snapshot(starter_failed=True))["starter_failed"] == "review"


def test_scan_clone_finds_ai_files_and_disclosures(tmp_path):
    (tmp_path / ".cursorrules").write_text("x")
    (tmp_path / "README.md").write_text("# Project\n\n## Use of AI\nI used ChatGPT to explain recursion.\n")
    found = a.scan_clone(str(tmp_path))
    assert found["ai_tool_files"] == [".cursorrules"] and found["ai_disclosure"] == "README.md (AI section)"
    (tmp_path / "docs").mkdir(); (tmp_path / "docs" / "AI-usage.md").write_text("x")
    assert a.scan_clone(str(tmp_path))["ai_disclosure"] == "docs/AI-usage.md"
    assert a.scan_clone(str(tmp_path / "missing")) == {"ai_tool_files": [], "ai_disclosure": None}


def _git(path, *args, date=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "s", "GIT_AUTHOR_EMAIL": "s@x", "GIT_COMMITTER_NAME": "s",
           "GIT_COMMITTER_EMAIL": "s@x"}
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, env=env)


@pytest.fixture
def repo(tmp_path):
    origin = tmp_path / "origin"; origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    for i, (day, msg) in enumerate([("2026-07-01", "start"), ("2026-07-10", "finish\n\nCo-authored-by: Claude <x@anthropic.com>"),
                                    ("2026-08-05", "late fix")]):
        (origin / "main.c").write_text(f"int v = {i};\n")
        _git(origin, "add", "."); _git(origin, "commit", "-q", "-m", msg, date=f"{day}T12:00:00+00:00")
    _git(origin, "checkout", "-q", "-b", "submission")
    (origin / "extra.c").write_text("x"); _git(origin, "add", "."); _git(origin, "commit", "-q", "-m", "sub", date="2026-07-20T12:00:00+00:00")
    _git(origin, "checkout", "-q", "main")
    return origin


def test_clone_checks_out_the_last_commit_before_the_deadline(repo, tmp_path):
    gh = GitHubService(token="", clone_dir=tmp_path / "clones")
    path, info = gh.clone_for_assignment(str(repo), "R1", deadline=datetime(2026, 8, 1, tzinfo=timezone.utc))
    assert (open(os.path.join(path, "main.c")).read()) == "int v = 1;\n"
    assert info["late_commits"] == 1 and info["commits_evaluated"] == 2 and info["ai_coauthored_commits"] == 1
    path, info = gh.clone_for_assignment(str(repo), "R1", deadline=datetime(2026, 6, 1, tzinfo=timezone.utc))
    assert info["no_commit_before_deadline"] and open(os.path.join(path, "main.c")).read() == "int v = 2;\n"


def test_clone_uses_the_chosen_branch_and_falls_back_when_missing(repo, tmp_path):
    gh = GitHubService(token="", clone_dir=tmp_path / "clones")
    path, info = gh.clone_for_assignment(str(repo), "R1", branch="submission")
    assert os.path.exists(os.path.join(path, "extra.c")) and not info["branch_missing"]
    path, info = gh.clone_for_assignment(str(repo), "R1", branch="nope")
    assert info["branch_missing"] and not os.path.exists(os.path.join(path, "extra.c"))
