"""Weekly evaluation workflow as a LangGraph graph with an owner approval gate.

Graph: sample (2%, PII removed) -> judge (score and reason) -> themes (low scores grouped) -> propose
(improvement list) -> gate. Without an owner decision, the run stops at `await`. The owner's decision
is recorded by `decide_proposal`; no change is applied by this code.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import Settings
from app.llm import RubricJudge
from app.store import Store
from app.tools import group_themes, judge_samples, propose_improvements, sample_conversations


class EvalState(TypedDict, total=False):
    samples: list[dict[str, Any]]
    scores: list[dict[str, Any]]
    themes: dict[str, list[str]]
    proposals: list[dict[str, Any]]
    status: str
    trace: list[str]


class EvaluationWorkflow:
    def __init__(self, store: Store, judge: RubricJudge, settings: Settings) -> None:
        self._store = store
        self._judge = judge
        self._settings = settings
        self._graph = self._build()

    def _build(self):
        graph = StateGraph(EvalState)
        graph.add_node("sample", self._sample)
        graph.add_node("judge", self._judge_node)
        graph.add_node("themes", self._themes)
        graph.add_node("propose", self._propose)
        graph.add_node("gate", self._gate)
        graph.add_edge(START, "sample")
        graph.add_edge("sample", "judge")
        graph.add_edge("judge", "themes")
        graph.add_edge("themes", "propose")
        graph.add_edge("propose", "gate")
        graph.add_edge("gate", END)
        return graph.compile()

    def _sample(self, state: EvalState) -> dict[str, Any]:
        samples = sample_conversations(self._store, self._settings.sample_rate)
        return {"samples": samples, "trace": [f"sampled:{len(samples)}"]}

    def _judge_node(self, state: EvalState) -> dict[str, Any]:
        scores = judge_samples(self._store, state["samples"])
        return {"scores": scores, "trace": [*state["trace"], f"judged:{len(scores)}:{self._judge.name}"]}

    def _themes(self, state: EvalState) -> dict[str, Any]:
        themes = group_themes(state["scores"], state["samples"])
        return {"themes": themes, "trace": [*state["trace"], f"themes:{len(themes)}"]}

    def _propose(self, state: EvalState) -> dict[str, Any]:
        proposals = propose_improvements(self._store, state["themes"])
        return {"proposals": proposals, "trace": [*state["trace"], f"proposals:{len(proposals)}"]}

    def _gate(self, state: EvalState) -> dict[str, Any]:
        return {"status": "awaiting_owner_decision", "trace": [*state["trace"], "gate"]}

    def run(self) -> EvalState:
        return self._graph.invoke({"trace": []})
