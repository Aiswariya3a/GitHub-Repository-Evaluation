"""Non-code submissions (README, PDF/Word reports, slides, images) reach the AI."""
import json
import zipfile

import pytest

from services.evaluation import rubric_evaluation_agent as agent_module
from services.evaluation.evidence_router import route_evidence, wants_documents
from services.ingestion.document_reader import discover_documents, mark_starter_documents
from services.ingestion.snapshot_builder import SnapshotBuilder


def _docx(path, paragraphs):
    body = "".join(f'<w:p><w:r><w:t>{p}</w:t></w:r></w:p>' for p in paragraphs)
    xml = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f'<w:body>{body}</w:body></w:document>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)


def _pdf(path, text):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path))
    c.drawString(72, 720, text)
    c.showPage()
    c.save()


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "README.md").write_text("# Bank system\n\nRun `make` then `./bank`.", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    _pdf(tmp_path / "docs" / "report.pdf", "Design of the transaction processing system")
    _docx(tmp_path / "docs" / "notes.docx", ["Test case 1: deposit", "Test case 2: withdraw"])
    from PIL import Image
    (tmp_path / "output").mkdir()
    Image.new("RGB", (640, 480)).save(tmp_path / "output" / "run.png")
    (tmp_path / "requirements.txt").write_text("flask\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "README.md").write_text("dependency readme", encoding="utf-8")
    (tmp_path / "main.c").write_text("int main(void){return 0;}", encoding="utf-8")
    return tmp_path


def test_finds_documents_and_reads_their_text(repo):
    docs = {d["path"]: d for d in discover_documents(str(repo))}
    assert set(docs) == {"README.md", "docs/report.pdf", "docs/notes.docx", "output/run.png"}
    assert list(docs)[0] == "README.md"
    assert "make" in docs["README.md"]["text"]
    assert "transaction processing" in docs["docs/report.pdf"]["text"] and docs["docs/report.pdf"]["pages"] == 1
    assert "withdraw" in docs["docs/notes.docx"]["text"]
    assert docs["output/run.png"]["text"] == "" and "640×480" in docs["output/run.png"]["note"]


def test_broken_files_are_listed_not_fatal(tmp_path):
    (tmp_path / "report.pdf").write_bytes(b"not really a pdf")
    (tmp_path / "notes.docx").write_bytes(b"not a zip")
    docs = {d["path"]: d for d in discover_documents(str(tmp_path))}
    assert set(docs) == {"report.pdf", "notes.docx"}
    assert all(d["note"].startswith("Could not read") for d in docs.values())


def test_unchanged_starter_documents_are_flagged(repo, tmp_path_factory):
    starter = tmp_path_factory.mktemp("starter")
    (starter / "README.md").write_text((repo / "README.md").read_text(encoding="utf-8"), encoding="utf-8")
    docs = discover_documents(str(repo))
    assert mark_starter_documents(docs, str(starter)) == 1
    evidence = route_evidence({"documents": docs, "files": []}, "Documentation", "readme_quality")
    readme = next(d for d in evidence["documents"] if d["path"] == "README.md")
    assert readme["from_starter"] and "text" not in readme
    assert evidence["documents"][-1]["path"] == "README.md"  # starter files go last


def test_readme_found_in_the_clone_even_if_github_said_no(repo):
    snap = SnapshotBuilder().build("u", "u", "t", "success", None, [], [], {"readme_exists": False}, None,
                                   documents=discover_documents(str(repo)))
    assert snap["github_metadata"]["readme_exists"] is True
    assert len(snap["documents"]) == 4 and snap["files"] == []


@pytest.mark.parametrize("key,text,expected", [
    ("readme_quality", "", True),
    ("project_report", "A PDF report explaining the design", True),
    ("output", "Screenshots of the program output", True),
    ("readme", "", True),
    ("sorting_logic", "Sorts the accounts by balance", False),
    ("modularity", "Code is split into functions", False),
])
def test_which_criteria_get_documents(key, text, expected):
    assert wants_documents(key, text) is expected


def test_evidence_puts_named_documents_first_and_leaves_code_criteria_alone(repo):
    snap = {"documents": discover_documents(str(repo)), "files": [{"path": "main.c", "content": "int main(){}"}],
            "github_metadata": {"readme_exists": True}}
    report = route_evidence(snap, "C9", "project_report", "Project report: a PDF report explaining the design")
    assert report["documents"][0]["path"] == "docs/report.pdf"
    assert report["files"] == [{"path": "main.c"}]  # custom doc criterion: code listed, source left out
    shots = route_evidence(snap, "C4", "output_screens", "Screenshots of the output")
    assert shots["documents"][0]["kind"] == "image"
    assert "documents" not in route_evidence(snap, "C2", "sorting_logic", "Sorting works")
    listing = route_evidence(snap, "repository", "file_organization")
    assert listing["documents"] and all("text" not in d for d in listing["documents"])


def test_snapshots_from_before_documents_are_unchanged():
    snap = {"files": [{"path": "README.md", "content": "x"}], "repo_stats": {}}
    assert "documents" not in route_evidence(snap, "Documentation", "readme_quality")


def test_documents_are_kept_whole_when_the_prompt_is_shortened(mocker):
    captured = {}

    class FakeOllama:
        def infer(self, **kw):
            captured.update(kw)
            return json.dumps({"criterion_key": "readme_quality", "category_code": "D", "score": 3, "max_score": 5,
                               "confidence": 0.8, "evidence": ["README.md"], "remarks": "ok"})

    agent = agent_module.RubricEvaluationAgent(FakeOllama())
    readme_text = "Run make then ./bank. " * 100
    evidence = {"documents": [{"path": "README.md", "kind": "readme", "text": readme_text}],
                "files": [{"path": f"f{i}.c", "content": "x" * 500} for i in range(40)]}
    agent.run({"criterion_key": "readme_quality", "category_code": "D", "criterion_name": "README",
               "max_score": 5, "evidence": evidence})
    prompt = captured["user_prompt"]
    assert readme_text.strip() in prompt.replace("\\n", "\n")
    assert "evidence truncated" in prompt
