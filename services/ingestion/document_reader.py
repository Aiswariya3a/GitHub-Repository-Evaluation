"""Non-code files a student submits: README, reports, Word/PDF documents, slides, images.

The code scan (file_discoverer) keeps only source files, so these never reached the
AI and documentation criteria were marked as if nothing had been handed in. This
module lists them with their type and size and reads the text out of the ones that
have text, so a criterion like "a PDF report in docs/ describing the design" can be
marked against what the student actually wrote.

Images are listed (name, folder, pixel size) but not looked at: the local models
read text only.
"""
from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from .file_discoverer import SKIP_DIRS

KINDS = {
    ".md": "markdown", ".markdown": "markdown",
    ".txt": "text", ".rst": "text", ".adoc": "text",
    ".pdf": "pdf",
    ".docx": "word",
    ".pptx": "slides",
    ".xlsx": "spreadsheet", ".csv": "spreadsheet",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".gif": "image", ".webp": "image", ".bmp": "image",
    ".svg": "image",
}
# .txt files that are configuration, not something a student wrote for the reader.
NOT_DOCUMENTS = re.compile(r"^(requirements.*|constraints|cmakelists|robots|license|licence|copying|notice)\.txt$", re.I)
MAX_FILE_BYTES = 25 * 1024 * 1024   # bigger files are listed but not read
MAX_DOCUMENTS = 60                  # per repository, README and docs/ first
MAX_IMAGES = 30
EXCERPT_CHARS = 6000                # text kept per document in the snapshot


def is_readme(path: Path) -> bool:
    return path.name.lower().split(".")[0] == "readme"


def kind_of(path: Path) -> str | None:
    if is_readme(path):
        return "readme"
    if NOT_DOCUMENTS.match(path.name):
        return None
    return KINDS.get(path.suffix.lower())


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            text = raw.decode(encoding)
            if encoding != "utf-16" or text.count("\x00") == 0:
                return text
        except UnicodeDecodeError:
            continue
    return ""


def _office_text(path: Path, member_pattern: str) -> tuple[str, int]:
    """Text of a .docx/.pptx (both are zip files of XML). Returns (text, parts read)."""
    with zipfile.ZipFile(path) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(member_pattern, n)),
                       key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)])
        chunks = []
        for name in names:
            root = ElementTree.fromstring(z.read(name))
            paragraphs = []
            for para in root.iter():
                if para.tag.endswith("}p"):
                    words = "".join(t.text or "" for t in para.iter() if t.tag.endswith("}t"))
                    if words.strip():
                        paragraphs.append(words)
            chunks.append("\n".join(paragraphs))
        return "\n\n".join(chunks), len(names)


def _pdf_text(path: Path) -> tuple[str, int, str]:
    """(text, pages, note). Scanned PDFs have no text layer: the note says so."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", 0, "PDF text could not be read (the pypdf package is not installed)."
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            return "", 0, "The PDF is password-protected, so its text could not be read."
    pages = len(reader.pages)
    parts, total = [], 0
    for page in reader.pages:
        try:
            chunk = page.extract_text() or ""
        except Exception:
            chunk = ""
        parts.append(chunk)
        total += len(chunk)
        if total > EXCERPT_CHARS * 2:
            break
    text = "\n".join(parts)
    note = "" if text.strip() else "No selectable text in this PDF (probably scanned or made of images)."
    return text, pages, note


def _image_note(path: Path) -> str:
    if path.suffix.lower() == ".svg":
        return "Image (SVG drawing). The AI can't see images; only that it was submitted."
    try:
        from PIL import Image
        with Image.open(path) as img:
            return f"Image, {img.width}×{img.height} pixels. The AI can't see images; only that it was submitted."
    except Exception:
        return "Image. The AI can't see images; only that it was submitted."


def file_hash(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def mark_starter_documents(documents: list[dict], starter_root: str) -> int:
    """Flag documents that are byte-for-byte the instructor's starter files. Returns how many."""
    root = Path(starter_root)
    starter = set()
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if path.is_file() and not path.is_symlink() and kind_of(path) and not any(p in SKIP_DIRS for p in rel.parts):
            try:
                starter.add(file_hash(path))
            except OSError:
                pass
    count = 0
    for doc in documents:
        if doc.get("sha1") in starter:
            doc["from_starter"] = True
            count += 1
    return count


def read_document(root: Path, path: Path, kind: str) -> dict:
    size = path.stat().st_size
    record = {"path": path.relative_to(root).as_posix(), "kind": kind, "size_bytes": size, "text": "", "note": "",
              "sha1": file_hash(path)}
    if kind == "image":
        record["note"] = _image_note(path)
        return record
    if size > MAX_FILE_BYTES:
        record["note"] = "File too large to read; only its name and size are known."
        return record
    try:
        if kind in ("readme", "markdown", "text") or path.suffix.lower() == ".csv":
            text = _read_text_file(path)
        elif kind == "pdf":
            text, record["pages"], record["note"] = _pdf_text(path)
        elif kind == "word":
            text, _ = _office_text(path, r"word/document\.xml")
        elif kind == "slides":
            text, record["pages"] = _office_text(path, r"ppt/slides/slide\d+\.xml")
        elif kind == "spreadsheet":
            text = ""
            record["note"] = "Spreadsheet; contents not read."
        else:
            text = ""
    except Exception as exc:  # a broken file must not stop the evaluation
        text = ""
        record["note"] = f"Could not read this file ({type(exc).__name__})."
    text = _clean(text)
    record["words"] = len(text.split())
    record["text"] = text[:EXCERPT_CHARS]
    record["text_truncated"] = len(text) > EXCERPT_CHARS
    return record


def _priority(rel: Path, kind: str) -> tuple:
    top_readme = kind == "readme" and len(rel.parts) == 1
    in_docs = any(p.lower() in ("docs", "doc", "documentation", "report", "reports") for p in rel.parts[:-1])
    return (not top_readme, kind != "readme", not in_docs, kind == "image", len(rel.parts), rel.as_posix().lower())


def discover_documents(root_path: str) -> list[dict]:
    """Documents in a cloned repository: README first, then docs/ folders, then the rest."""
    root = Path(root_path)
    if not root.is_dir():
        return []
    found = []
    for path in root.rglob("*"):
        if path.is_dir() or path.is_symlink():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        kind = kind_of(path)
        if kind:
            found.append((rel, path, kind))
    found.sort(key=lambda item: _priority(item[0], item[2]))
    documents, images = [], 0
    for rel, path, kind in found:
        if len(documents) >= MAX_DOCUMENTS:
            break
        if kind == "image":
            images += 1
            if images > MAX_IMAGES:
                continue
        try:
            documents.append(read_document(root, path, kind))
        except OSError:
            continue
    return documents
