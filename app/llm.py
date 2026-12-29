"""Judge model adapter. Offline, the judge is the deterministic rubric in judge.py (used by tests and the demo).

A judge model (for example Bedrock) would replace `score` here. It would still have to return a reason,
and the agreement check in tools.py still applies to whatever it returns.
"""

from __future__ import annotations

from typing import Any

from app.judge import judge_rubric


class RubricJudge:
    name = "rubric-v1"

    def score(self, conversation: dict[str, Any]) -> dict[str, Any]:
        return judge_rubric(conversation)


def build_judge() -> RubricJudge:
    return RubricJudge()
