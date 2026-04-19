"""State schema for the PR reviewer graph.

The TypedDict is the graph's working memory. The Pydantic models are used for
structured LLM output and as value types inside the state.
"""

from __future__ import annotations

from operator import add
from typing import Annotated, Literal, Optional, TypedDict

from pydantic import BaseModel, Field


# ---- value types inside the state ----

class FileDiff(BaseModel):
    path: str
    patch: str
    status: Literal["added", "modified", "removed", "renamed", "copied", "changed"]


class FindingDraft(BaseModel):
    """What the reviewer LLM returns for a single file (no file path yet)."""

    line: Optional[int] = Field(
        default=None,
        description="Line number in the NEW file (right side of diff). Omit if not line-specific.",
    )
    severity: Literal["critical", "major", "minor", "nit"]
    category: Literal["security", "correctness", "performance", "style", "maintainability"]
    message: str = Field(description="The issue, concise, <= 200 chars")
    suggestion: Optional[str] = Field(default=None, description="Concrete fix if applicable")


class Finding(FindingDraft):
    """A FindingDraft enriched with the file path before it enters state."""

    file: str


class FileReview(BaseModel):
    """Structured output shape for the analyze_file node."""

    findings: list[FindingDraft] = Field(default_factory=list)


class Critique(BaseModel):
    verdict: Literal["pass", "fail"]
    notes: str = Field(description="Why it passed or failed, <= 300 chars")


# ---- the graph's state ----

class ReviewState(TypedDict, total=False):
    # input
    pr_url: str

    # populated by fetch
    owner: str
    repo: str
    pr_number: int
    title: str
    description: str
    diff_files: list[FileDiff]

    # populated by parallel analyze_file calls (reducer appends)
    findings: Annotated[list[Finding], add]

    # populated by critic
    critique: Optional[Critique]

    # populated by format
    final_review: Optional[str]

    # populated by post (after HITL gate)
    posted: bool
