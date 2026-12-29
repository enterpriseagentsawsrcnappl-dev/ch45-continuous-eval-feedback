import asyncio

import pytest

from app import mcp_server


@pytest.fixture(autouse=True)
def bound(store, settings):
    mcp_server.bind(store, settings)


def test_mcp_server_exposes_the_three_evaluation_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"evaluation.run", "scores.explain", "improvement.decide"}


def test_mcp_evaluation_run_stops_at_gate():
    result = asyncio.run(mcp_server.mcp.call_tool("evaluation.run", {"role": "eval-operator"}))
    assert "awaiting_owner_decision" in str(result)


def test_mcp_improvement_decide_denied_for_operator():
    with pytest.raises(Exception, match="may not decide"):
        asyncio.run(mcp_server.mcp.call_tool("improvement.decide", {"role": "eval-operator", "proposal_id": "IMP-x", "decision": "approve"}))
