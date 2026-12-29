import pytest
from fastapi.testclient import TestClient

from app import main
from app.seed import seed
from app.store import MemoryStore

OPERATOR = {"X-Role": "eval-operator"}
OWNER = {"X-Role": "service-owner"}
CUSTOMER = {"X-Role": "customer"}
AUDITOR = {"X-Role": "auditor"}


@pytest.fixture
def client():
    store = MemoryStore()
    seed(store)
    main._state["store"] = store
    return TestClient(main.app)


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}


def test_missing_role_is_unauthenticated(client):
    r = client.get("/v1/samples")
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"


def test_customer_cannot_run_evaluation(client):
    assert client.post("/v1/evaluations/runs", headers=CUSTOMER).status_code == 403


def test_run_then_agreement_and_themes(client):
    run = client.post("/v1/evaluations/runs", headers=OPERATOR)
    body = run.json()
    assert run.status_code == 201 and body["status"] == "awaiting_owner_decision"
    assert client.get("/v1/agreement", headers=AUDITOR).json()["agreement"] >= 0.8
    assert isinstance(client.get("/v1/themes", headers=AUDITOR).json(), dict)


def test_feedback_by_customer_is_masked(client):
    r = client.post("/v1/feedback", json={"answer_id": "CONV-001", "helpful": False, "comment": "call +44 7700 900123"},
                    headers=CUSTOMER)
    assert r.status_code == 201 and "900123" not in r.json()["comment"]


def test_owner_decides_a_proposal_and_second_decision_is_409(client):
    client.post("/v1/evaluations/runs", headers=OPERATOR)
    proposals = client.get("/v1/improvements", headers=AUDITOR).json()
    pid = proposals[0]["id"]
    assert client.post(f"/v1/improvements/{pid}/decision", json={"decision": "approve"}, headers=OPERATOR).status_code == 403
    first = client.post(f"/v1/improvements/{pid}/decision", json={"decision": "approve"}, headers=OWNER)
    assert first.status_code == 200 and first.json()["applied"] is False
    again = client.post(f"/v1/improvements/{pid}/decision", json={"decision": "reject"}, headers=OWNER)
    assert again.status_code == 409


def test_unknown_proposal_is_404(client):
    assert client.post("/v1/improvements/IMP-none/decision", json={"decision": "approve"}, headers=OWNER).status_code == 404


def test_openapi_documents_routes(client):
    spec = client.get("/openapi.json").json()
    for path in ("/v1/evaluations/runs", "/v1/feedback", "/v1/improvements/{proposal_id}/decision"):
        assert "summary" in next(iter(spec["paths"][path].values()))
