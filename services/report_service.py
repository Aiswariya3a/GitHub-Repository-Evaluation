from __future__ import annotations
import tempfile
from pathlib import Path

from .repository_service import RepositoryService


class ReportService:
    def __init__(self, root: Path, repositories: RepositoryService):
        self.root, self.repositories = root, repositories

    def _run(self, build):
        temp = tempfile.TemporaryDirectory(prefix="evaluation-report-")
        try:
            return temp, Path(build(temp.name))
        except (LookupError, ValueError):
            temp.cleanup()
            raise
        except Exception as exc:
            temp.cleanup()
            raise RuntimeError(f"The PDF report could not be generated: {exc}") from exc

    def generate(self, session_id: str):
        from pdf_gen import generate_pdf  # lazy: pdf_gen imports services
        return self._run(lambda directory: generate_pdf(session_id, directory))

    def generate_repository(self, session_id: str, repository_id: str):
        from pdf_gen import generate_repository_pdf
        return self._run(lambda directory: generate_repository_pdf(session_id, repository_id, directory))
