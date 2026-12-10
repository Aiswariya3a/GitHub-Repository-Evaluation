from dataclasses import dataclass
from pathlib import Path

from database import initialize_database

from .auth_service import AuthService
from .evaluation.pipeline_service import PipelineService
from .report_service import ReportService
from .repository_service import RepositoryService
from .review_service import ReviewService
from .rubric_service import RubricService
from .session_service import SessionService


@dataclass
class ServiceContainer:
    sessions: SessionService
    repositories: RepositoryService
    evaluations: PipelineService
    reports: ReportService
    rubrics: RubricService
    reviews: ReviewService
    auth: AuthService

    @classmethod
    def build(cls, root: Path):
        # Create tables before any service queries them (fresh databases start empty).
        initialize_database()
        rubrics = RubricService()
        sessions = SessionService(default_rubric_version_id=rubrics.default_version_id)
        repositories = RepositoryService()
        repositories.recover_interrupted_evaluations()
        try:
            pipeline = PipelineService()
        except Exception as exc:
            raise RuntimeError(f"Failed to initialize PipelineService: {exc}") from exc
        reviews = ReviewService()
        auth = AuthService()
        return cls(sessions, repositories, pipeline, ReportService(root, repositories), rubrics, reviews, auth)
