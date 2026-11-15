"""The coach's structured response, validated with Pydantic (spec §4.4)."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

NOTEBOOK_MAX_WORDS = 700  # hard cap; the prompt asks for at most 600

Score = Annotated[int, Field(ge=1, le=5)]


class FindingVerdict(BaseModel):
    finding_id: int
    verdict: Literal["confirmed", "rejected"]
    note: str | None = None


class AddedFinding(BaseModel):
    kind: str
    term: str
    start_idx: int
    end_idx: int
    note: str


class Issue(BaseModel):
    title: str
    quote: str
    start_idx: int | None
    end_idx: int | None
    why: str
    better_version: str


class Strength(BaseModel):
    title: str
    quote: str | None = None
    note: str


class NextFocus(BaseModel):
    title: str
    instruction: str


class Suggestion(BaseModel):
    original: str
    suggested: str


class Rubric(BaseModel):
    clarity: Score
    structure: Score
    concision: Score
    vocabulary: Score
    confidence: Score
    fluency: Score


class ReviewResponse(BaseModel):
    finding_verdicts: list[FindingVerdict]
    added_findings: list[AddedFinding]
    gist: str
    issues: list[Issue] = Field(min_length=2, max_length=3)
    strengths: list[Strength] = Field(min_length=1, max_length=2)
    progress: str
    focus_followed: Literal["yes", "partly", "no", "n/a"]
    focus_next: NextFocus
    suggestions: list[Suggestion]
    rubric: Rubric
    notebook: str

    @field_validator("notebook")
    @classmethod
    def _notebook_cap(cls, v: str) -> str:
        n = len(v.split())
        if n > NOTEBOOK_MAX_WORDS:
            raise ValueError(f"notebook has {n} words; at most {NOTEBOOK_MAX_WORDS}")
        return v


def review_json_schema() -> dict:
    return ReviewResponse.model_json_schema()
