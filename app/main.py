"""HTTP API for the continuous evaluation and feedback loop. Swagger UI at /docs, OpenAPI at /openapi.json.

The caller's role comes from the X-Role header set by the gateway, never from the body.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import mcp_server
from app.agent import EvaluationWorkflow
from app.config import Settings, get_settings
from app.llm import build_judge
from app.seed import seed
from app.store import Store, build_store
from app.tools import agreement, authorize, decide_proposal, group_themes, record_feedback

app = FastAPI(
    title="Continuous Evaluation and Feedback Loop (ch45)",
    version="0.1.0",
    description="Samples 2% of daily conversations with PII removed, scores them against a rubric with reasons, "
                "groups low scores into themes, records user feedback, and proposes weekly improvements. No change "
                "is applied without the service owner's decision. A LangGraph workflow holds the gate. "
                "PRD: PRD-CH45-CONTINUOUS-EVAL-FEEDBACK.",
)


class ErrorOut(BaseModel):
    code: str
    message: str


class RunOut(BaseModel):
    samples: int
    scores: int
    themes: dict[str, list[str]]
    proposals: int
    status: str
    trace: list[str]


class FeedbackIn(BaseModel):
    answer_id: str = Field(min_length=3, max_length=40, examples=["CONV-012"])
    helpful: bool
    comment: str = Field(default="", max_length=300)


class FeedbackOut(BaseModel):
    answer_id: str
    helpful: bool
    comment: str


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]


class ProposalOut(BaseModel):
    id: str
    theme: str
    evidence_count: int
    suggestion: str
    status: str
    applied: bool
    decided_by: str | None = None


_state: dict[str, Any] = {}


def get_store() -> Store:
    return _state["store"]


def get_role(request: Request) -> str:
    role = request.headers.get("X-Role")
    if not role:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "X-Role header is required"})
    return role


def require(action: str):
    def check(role: str = Depends(get_role)) -> str:
        try:
            authorize(role, action)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail={"code": "forbidden", "message": str(exc)}) from exc
        return role
    return check


@app.on_event("startup")
def startup() -> None:
    settings: Settings = get_settings()
    store = build_store(settings.database_url)
    seed(store)
    _state["store"] = store
    mcp_server.bind(store, settings)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=detail)


@app.get("/health/live", tags=["health"], summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"], summary="Readiness probe")
def ready() -> dict[str, Any]:
    s = get_settings()
    return {"status": "ok", "sample_rate": s.sample_rate, "store": "postgres" if s.database_url else "memory"}


@app.post("/v1/evaluations/runs", response_model=RunOut, status_code=201, tags=["evaluation"],
          summary="Run the weekly workflow: sample, judge, group themes, propose; stops at the owner gate",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def run_evaluation(role: str = Depends(require("run"))) -> RunOut:
    state = EvaluationWorkflow(get_store(), build_judge(), get_settings()).run()
    return RunOut(samples=len(state["samples"]), scores=len(state["scores"]), themes=state["themes"],
                  proposals=len(state["proposals"]), status=state["status"], trace=state["trace"])


@app.get("/v1/agreement", tags=["evaluation"], summary="Judge and human agreement on the labelled set",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def get_agreement(role: str = Depends(require("read"))) -> dict[str, Any]:
    return agreement(get_store())


@app.get("/v1/samples", tags=["evaluation"], summary="Sampled conversations (PII removed)",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def samples(role: str = Depends(require("read"))) -> list[dict[str, Any]]:
    return get_store().list("sample")


@app.get("/v1/themes", tags=["evaluation"], summary="Low-scoring samples grouped by theme",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def themes(role: str = Depends(require("read"))) -> dict[str, list[str]]:
    store = get_store()
    return group_themes(store.list("score"), store.list("sample"))


@app.post("/v1/feedback", response_model=FeedbackOut, status_code=201, tags=["feedback"],
          summary="Record a customer's feedback on an answer (comment masked)",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def feedback(body: FeedbackIn, role: str = Depends(require("feedback"))) -> FeedbackOut:
    record = record_feedback(get_store(), role, body.answer_id, body.helpful, body.comment)
    return FeedbackOut(answer_id=record["answer_id"], helpful=record["helpful"], comment=record["comment"])


@app.get("/v1/improvements", response_model=list[ProposalOut], tags=["improvements"],
         summary="Weekly improvement list (proposals awaiting the owner)",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def improvements(role: str = Depends(require("read"))) -> list[ProposalOut]:
    return [ProposalOut(**p) for p in sorted(get_store().list("proposal"), key=lambda p: p["id"])]


@app.post("/v1/improvements/{proposal_id}/decision", response_model=ProposalOut, tags=["improvements"],
          summary="Service owner approves or rejects a proposal (nothing is applied here)",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def decide(proposal_id: str, body: DecisionIn, role: str = Depends(require("decide"))) -> ProposalOut:
    try:
        proposal = decide_proposal(get_store(), role, proposal_id, body.decision)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "already_decided", "message": str(exc)}) from exc
    if proposal is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "proposal not found"})
    return ProposalOut(**proposal)
