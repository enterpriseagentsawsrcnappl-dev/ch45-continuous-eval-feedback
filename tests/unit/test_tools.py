import re

import pytest

from app.judge import judge_rubric
from app.tools import (agreement, authorize, decide_proposal, group_themes, judge_samples, propose_improvements,
                       record_feedback, remove_pii, sample_conversations)

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\+?\d[\d -]{8,}\d")


def test_pii_removal_leaves_zero_leaks_on_seeded_data(store):
    samples = sample_conversations(store, 1.0)  # every seeded conversation, to test the removal on all PII
    assert len(samples) == 1400
    for s in samples:
        text = s["question"] + " " + s["answer"]
        assert not EMAIL.search(text) and not PHONE.search(text), s["id"]


def test_sampling_keeps_about_two_percent_and_is_deterministic(store):
    first = [s["id"] for s in sample_conversations(store, 0.02)]
    second = [s["id"] for s in sample_conversations(store, 0.02)]
    assert first == second and 15 <= len(first) <= 45


def test_samples_do_not_carry_customer_ids(store):
    sample = sample_conversations(store, 1.0)[0]
    assert "customer_id" not in sample


def test_each_score_has_a_reason(store):
    samples = sample_conversations(store, 0.1)
    scores = judge_samples(store, samples)
    assert scores and all(s["reason"] for s in scores)


def test_rubric_penalises_missing_citation_and_banned_phrase():
    no_cite = judge_rubric({"answer": "Do the steps.", "handoff": False})
    banned = judge_rubric({"answer": "That is not my problem [kb-billing-1].", "handoff": False})
    assert no_cite["score"] == 3 and "grounded" in no_cite["reason"]
    assert banned["score"] == 2 and "tone" in banned["reason"]


def test_agreement_is_at_least_80_percent_on_fifty_labels(store):
    stats = agreement(store)
    assert stats["labelled"] == 50 and stats["agreement"] >= 0.80


def test_low_scores_are_grouped_by_theme(store):
    samples = sample_conversations(store, 1.0)
    scores = judge_samples(store, samples)
    themes = group_themes(scores, samples)
    assert themes and all(isinstance(v, list) for v in themes.values())
    assert "tone" in themes or "access" in themes


def test_feedback_comment_is_masked_and_only_customers_may_send(store):
    record = record_feedback(store, "customer", "CONV-001", False, "Email me at jane@example.test please")
    assert "jane@example.test" not in record["comment"]
    with pytest.raises(PermissionError):
        record_feedback(store, "service-owner", "CONV-001", True, "")


def test_no_change_is_applied_without_owner_approval(store):
    themes = {"billing": ["S-1", "S-2"]}
    [proposal] = propose_improvements(store, themes)
    assert proposal["status"] == "proposed" and proposal["applied"] is False
    with pytest.raises(PermissionError):
        decide_proposal(store, "eval-operator", proposal["id"], "approve")
    decided = decide_proposal(store, "service-owner", proposal["id"], "approve")
    assert decided["status"] == "approved" and decided["applied"] is False


def test_decided_proposal_is_not_reset_by_a_later_run(store):
    themes = {"billing": ["S-1", "S-2"]}
    propose_improvements(store, themes)
    decide_proposal(store, "service-owner", "IMP-billing", "reject")
    assert propose_improvements(store, themes) == []
    assert store.get("proposal", "IMP-billing")["status"] == "rejected"


def test_deny_by_default_for_roles():
    with pytest.raises(PermissionError):
        authorize(None, "read")
    with pytest.raises(PermissionError):
        authorize("customer", "run")
    with pytest.raises(PermissionError):
        authorize("auditor", "decide")


def test_remove_pii_masks_phone_and_email():
    assert remove_pii("a@b.test or +44 7700 900123") == "[removed-email] or [removed-phone]"
