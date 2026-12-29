"""Evaluation tools: sampling with PII removal, judging, agreement, themes, feedback and improvement proposals.

Rules enforced in code:
- sampling is deterministic and keeps 2% by default; sampled text is masked before it is stored;
- a proposal changes nothing: it is stored as `proposed`, and only the service owner's decision moves it;
- the judge never writes to the product; feedback is recorded against the answer id only.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.judge import judge_rubric
from app.store import Store

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"\+?\d[\d -]{8,}\d")
ROLE_ACTIONS = {
    "eval-operator": {"run", "read"},
    "service-owner": {"read", "decide"},
    "customer": {"feedback"},
    "auditor": {"read"},
}
THEMES = {"billing": ["bill", "charge", "invoice"], "outage": ["signal", "outage", "down"],
          "access": ["password", "locked", "login"], "plan": ["plan", "upgrade", "downgrade"],
          "tone": ["not my problem"], "unresolved": ["human"]}


def authorize(role: str | None, action: str) -> None:
    """Deny by default: unknown roles and actions not granted to the role raise PermissionError."""
    if not role or action not in ROLE_ACTIONS.get(role, set()):
        raise PermissionError(f"role {role!r} may not {action}")


def remove_pii(text: str) -> str:
    """Remove e-mail addresses and phone numbers. Applied before any sample is stored."""
    return PHONE_RE.sub("[removed-phone]", EMAIL_RE.sub("[removed-email]", text))


def _bucket(conversation_id: str) -> float:
    return int(hashlib.sha256(conversation_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def sample_conversations(store: Store, rate: float) -> list[dict[str, Any]]:
    """Deterministic sample of the day's conversations. The customer id is dropped from samples."""
    chosen = []
    for conv in sorted(store.list("conversation"), key=lambda c: c["id"]):
        if _bucket(conv["id"]) < rate:
            sample = {"id": f"S-{conv['id']}", "conversation_id": conv["id"], "topic": conv["topic"],
                      "question": remove_pii(conv["question"]), "answer": remove_pii(conv["answer"]),
                      "handoff": conv["handoff"]}
            chosen.append(store.put("sample", sample))
    return chosen


def judge_samples(store: Store, samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scored = []
    for sample in samples:
        verdict = judge_rubric(sample)
        scored.append(store.put("score", {"id": f"SC-{sample['id']}", "sample_id": sample["id"],
                                          "conversation_id": sample["conversation_id"], "score": verdict["score"],
                                          "reason": verdict["reason"]}))
    return scored


def agreement(store: Store) -> dict[str, Any]:
    """Share of labelled conversations where the judge and the human score are within one point."""
    labels = {l["id"]: l["human_score"] for l in store.list("label")}
    judged = {c["id"]: judge_rubric(c)["score"] for c in store.list("conversation") if c["id"] in labels}
    if not labels:
        return {"labelled": 0, "agreement": 0.0}
    agree = sum(abs(judged[k] - labels[k]) <= 1 for k in labels)
    return {"labelled": len(labels), "agreement": round(agree / len(labels), 3)}


def group_themes(scores: list[dict[str, Any]], samples: list[dict[str, Any]], threshold: int = 3) -> dict[str, list[str]]:
    """Group low-scoring samples (score below threshold) by the first theme their text matches."""
    by_id = {s["id"]: s for s in samples}
    themes: dict[str, list[str]] = {}
    for score in scores:
        if score["score"] >= threshold:
            continue
        text = (by_id[score["sample_id"]]["question"] + " " + by_id[score["sample_id"]]["answer"]).lower()
        theme = next((name for name, words in THEMES.items() if any(w in text for w in words)), "other")
        themes.setdefault(theme, []).append(score["sample_id"])
    return dict(sorted(themes.items()))


def record_feedback(store: Store, role: str, answer_id: str, helpful: bool, comment: str) -> dict[str, Any]:
    authorize(role, "feedback")
    return store.put("feedback", {"answer_id": answer_id, "helpful": helpful, "comment": remove_pii(comment)[:300]})


def propose_improvements(store: Store, themes: dict[str, list[str]], min_count: int = 2) -> list[dict[str, Any]]:
    """One proposal per theme with at least min_count low scores. Every proposal starts as `proposed`."""
    proposals = []
    for theme, sample_ids in themes.items():
        if len(sample_ids) < min_count:
            continue
        existing = store.get("proposal", f"IMP-{theme}")
        if existing and existing["status"] != "proposed":
            continue  # a decided proposal is never reset by a later run
        proposals.append(store.put("proposal", {
            "id": f"IMP-{theme}", "theme": theme, "evidence_count": len(sample_ids),
            "suggestion": f"Review the {theme} answers and the knowledge article they cite (human review).",
            "status": "proposed", "applied": False}))
    return proposals


def decide_proposal(store: Store, role: str, proposal_id: str, decision: str) -> dict[str, Any] | None:
    """Only the service owner decides. A decision records approval or rejection; nothing is applied here."""
    authorize(role, "decide")
    proposal = store.get("proposal", proposal_id)
    if proposal is None:
        return None
    if proposal["status"] != "proposed":
        raise ValueError("proposal already decided")
    proposal["status"] = "approved" if decision == "approve" else "rejected"
    proposal["decided_by"] = role
    proposal["applied"] = False  # a change is applied outside this service, by the owning team
    return store.put("proposal", proposal)
