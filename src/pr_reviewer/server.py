"""FastAPI wrapper around the PR reviewer graph.

Two-step HTTP flow that mirrors the Studio interrupt UX:

    POST /review                        -> runs graph until interrupt, returns thread_id + preview
    POST /review/{thread_id}/approve    -> resumes the graph with the human's decision

State between the two calls is held by an in-memory checkpointer. On Render's
free tier the service spins down after idle and any pending threads are lost —
acceptable for a learning deploy, not for production.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from .graph import build_graph

checkpointer = MemorySaver()
graph = build_graph(checkpointer=checkpointer)

app = FastAPI(title="LangGraph PR Reviewer", version="0.1.0")


class ReviewRequest(BaseModel):
    pr_url: str = Field(description="Full GitHub PR URL")


class ReviewResponse(BaseModel):
    thread_id: str
    preview: str | None
    pending_approval: bool


class ApproveRequest(BaseModel):
    approve: bool


class ApproveResponse(BaseModel):
    posted: bool


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/review", response_model=ReviewResponse)
async def start_review(req: ReviewRequest) -> ReviewResponse:
    thread_id = str(uuid.uuid4())
    try:
        result = await graph.ainvoke({"pr_url": req.pr_url}, config=_config(thread_id))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Review failed: {e}") from e

    return ReviewResponse(
        thread_id=thread_id,
        preview=result.get("final_review"),
        pending_approval="__interrupt__" in result,
    )


@app.post("/review/{thread_id}/approve", response_model=ApproveResponse)
async def approve_review(thread_id: str, req: ApproveRequest) -> ApproveResponse:
    try:
        result = await graph.ainvoke(
            Command(resume={"approve": req.approve}),
            config=_config(thread_id),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Resume failed: {e}") from e

    return ApproveResponse(posted=bool(result.get("posted")))
