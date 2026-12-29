"""LLM-as-judge stand-in: a deterministic rubric with a reason for every score.

Criteria (each failed one costs points): grounded (cites a knowledge article), tone (no banned phrase),
resolved (answered rather than handed off). The judge only scores; it never changes anything.
"""

from __future__ import annotations

import re
from typing import Any

CITATION_RE = re.compile(r"\[kb-[a-z]+-\d+\]")
BANNED = ("not my problem",)


def judge_rubric(conversation: dict[str, Any]) -> dict[str, Any]:
    answer = conversation["answer"].lower()
    reasons: list[str] = []
    score = 5
    if not CITATION_RE.search(conversation["answer"]):
        score -= 2
        reasons.append("grounded: no knowledge article cited")
    if any(phrase in answer for phrase in BANNED):
        score -= 3
        reasons.append("tone: banned phrase used")
    if conversation.get("handoff"):
        score -= 1
        reasons.append("resolved: handed off to a person")
    score = max(1, score)
    return {"score": score, "reason": "; ".join(reasons) if reasons else "all criteria met"}
