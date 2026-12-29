from app.tools import decide_proposal


def test_weekly_workflow_stops_at_owner_gate_and_lists_improvements(store, workflow):
    state = workflow.run()
    assert state["status"] == "awaiting_owner_decision"
    assert state["proposals"] and all(p["status"] == "proposed" for p in state["proposals"])
    assert store.list("proposal")


def test_workflow_trace_names_each_stage(workflow):
    trace = workflow.run()["trace"]
    names = [t.split(":")[0] for t in trace]
    assert names[:5] == ["sampled", "judged", "themes", "proposals", "gate"]


def test_owner_decision_after_run_changes_only_the_record(store, workflow):
    workflow.run()
    pid = store.list("proposal")[0]["id"]
    decided = decide_proposal(store, "service-owner", pid, "approve")
    assert decided["applied"] is False
