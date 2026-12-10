"""Multi-agent SLM evaluation pipeline — agents, schemas, and orchestrator."""

from .agent_base import BaseAgent
from .schemas import (
    REPO_UNDERSTANDING_SCHEMA,
    CODE_UNDERSTANDING_SCHEMA,
    COLLABORATION_SCHEMA,
    CRITERION_EVALUATION_SCHEMA,
    FEEDBACK_SCHEMA,
)
from .ollama_router import (
    REPO_UNDERSTANDING_SYSTEM_PROMPT,
    CODE_UNDERSTANDING_SYSTEM_PROMPT,
    COLLABORATION_SYSTEM_PROMPT,
)
from .repo_understanding_agent import RepoUnderstandingAgent
from .code_understanding_agent import CodeUnderstandingAgent
from .collaboration_agent import CollaborationAgent
from .rubric_evaluation_agent import RubricEvaluationAgent, RUBRIC_EVALUATION_SYSTEM_PROMPT
from .score_aggregator import aggregate_scores
from .evidence_router import route_evidence, EVIDENCE_ROUTING_MAP
from .orchestrator import EvaluationOrchestrator
from .pipeline_service import PipelineService
from .feedback_agent import FeedbackAgent, FEEDBACK_SYSTEM_PROMPT

__all__ = [
    "BaseAgent",
    "REPO_UNDERSTANDING_SCHEMA",
    "CODE_UNDERSTANDING_SCHEMA",
    "COLLABORATION_SCHEMA",
    "CRITERION_EVALUATION_SCHEMA",
    "FEEDBACK_SCHEMA",
    "REPO_UNDERSTANDING_SYSTEM_PROMPT",
    "CODE_UNDERSTANDING_SYSTEM_PROMPT",
    "COLLABORATION_SYSTEM_PROMPT",
    "RUBRIC_EVALUATION_SYSTEM_PROMPT",
    "FEEDBACK_SYSTEM_PROMPT",
    "RepoUnderstandingAgent",
    "CodeUnderstandingAgent",
    "CollaborationAgent",
    "RubricEvaluationAgent",
    "FeedbackAgent",
    "EvaluationOrchestrator",
    "PipelineService",
    "aggregate_scores",
    "route_evidence",
    "EVIDENCE_ROUTING_MAP",
]
