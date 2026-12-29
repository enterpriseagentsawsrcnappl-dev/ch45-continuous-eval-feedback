"""Demo data: 1,400 synthetic conversations (seven days of 200) and a 50-item human-labelled subset. Contact details are invented.

Some conversations contain fake e-mail addresses and phone numbers, so PII removal can be tested.
"""

from __future__ import annotations

from typing import Any

from app.judge import judge_rubric
from app.store import Store

ARTICLES = ["kb-billing-1", "kb-outage-1", "kb-password-1", "kb-plan-1"]
TOPICS = [
    ("billing", "why is my bill higher this month"),
    ("outage", "my phone has no signal since morning"),
    ("password", "I am locked out of my account"),
    ("plan", "can I change my plan to premium"),
]
BANNED = "not my problem"
PII_TEXT = ["Contact me at fake.user@example.test", "Call me on +44 7700 900123", "My number is 07700 900456"]


def build_conversations(days: int = 7, per_day: int = 200) -> list[dict[str, Any]]:
    rows = []
    for i in range(days * per_day):
        topic, question = TOPICS[i % len(TOPICS)]
        citation = ARTICLES[i % len(ARTICLES)]
        answer = f"Here is what to do [{citation}]: follow the steps in the article for {topic}."
        if i % 9 == 0:                       # no citation: grounded check fails
            answer = f"Here is what to do: follow the steps for {topic}."
        if i % 13 == 0:                      # banned phrase: tone check fails
            answer = f"That is {BANNED}. Try again [{citation}]."
        handoff = i % 17 == 0                # unresolved: handed off
        if handoff:
            answer = "I'm connecting you with a member of our support team."
        if i % 5 == 0:                       # personal details inside the question
            question = f"{question}. {PII_TEXT[i % len(PII_TEXT)]}"
        rows.append({"id": f"CONV-{i:03d}", "customer_id": f"CUST-{i % 40:03d}", "topic": topic, "question": question,
                     "answer": answer, "handoff": handoff, "day": f"2026-12-{22 + i // per_day:02d}"})
    return rows


CONVERSATIONS = build_conversations()


def seed(store: Store) -> None:
    if store.list("conversation"):
        return
    for index, row in enumerate(CONVERSATIONS):
        store.put("conversation", row)
        if index % 28 == 0:  # 50 labelled items; 9 of them are two points away from the judge (synthetic labels).
            base = judge_rubric(row)["score"]
            human = base if index % 168 else (base - 2 if base >= 4 else base + 2)
            store.put("label", {"id": row["id"], "human_score": human})
