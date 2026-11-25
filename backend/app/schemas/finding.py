from enum import Enum

from pydantic import BaseModel, Field


class Aspect(str, Enum):
    ATTENTION_MECHANISM = "attention_mechanism"
    MEMORY_COMPLEXITY = "memory_complexity"
    TIME_COMPLEXITY = "time_complexity"
    TRAINING_EFFICIENCY = "training_efficiency"
    EXPERIMENTAL_PERFORMANCE = "experimental_performance"
    INPUT_REPRESENTATION = "input_representation"
    OTHER = "other"


class Finding(BaseModel):
    claim: str
    aspect: Aspect
    page: int | None = None
    evidence: str


class DocumentFindings(BaseModel):
    filename: str
    findings: list[Finding] = Field(
        default_factory=list
    )