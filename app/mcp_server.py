"""MCP server exposing the evaluation tools (Model Context Protocol, official Python SDK / FastMCP).

Run over stdio for an MCP client:  python -m app.mcp_server
Each tool takes `role`, which the host passes after its own check; `authorize` still applies.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app import tools as eval_tools
from app.agent import EvaluationWorkflow
from app.config import Settings, get_settings
from app.llm import build_judge
from app.seed import seed
from app.store import Store, build_store

mcp = FastMCP("continuous-eval-feedback")
_store: Store | None = None
_settings: Settings | None = None


def bind(store: Store, settings: Settings | None = None) -> None:
    global _store, _settings
    _store, _settings = store, settings or get_settings()


def _s() -> Store:
    global _store
    if _store is None:
        store = build_store(get_settings().database_url)
        seed(store)
        bind(store)
    assert _store is not None
    return _store


@mcp.tool(name="evaluation.run")
def evaluation_run(role: str) -> dict[str, Any]:
    """Run the weekly workflow up to the owner gate. Requires run."""
    eval_tools.authorize(role, "run")
    state = EvaluationWorkflow(_s(), build_judge(), _settings or get_settings()).run()
    return {"status": state["status"], "themes": state["themes"], "proposals": len(state["proposals"])}


@mcp.tool(name="scores.explain")
def scores_explain(role: str, sample_id: str) -> dict[str, Any] | None:
    """The score and reason for a sample. Requires read."""
    eval_tools.authorize(role, "read")
    return next((s for s in _s().list("score") if s["sample_id"] == sample_id), None)


@mcp.tool(name="improvement.decide")
def improvement_decide(role: str, proposal_id: str, decision: str) -> dict[str, Any] | None:
    """Owner approves or rejects a proposal. Requires decide. Nothing is applied."""
    return eval_tools.decide_proposal(_s(), role, proposal_id, decision)


if __name__ == "__main__":
    mcp.run()
