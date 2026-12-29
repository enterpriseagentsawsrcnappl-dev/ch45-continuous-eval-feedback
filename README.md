# Continuous Evaluation and Feedback Loop (ch45)

A customer-care quality loop. Each week it samples 2% of conversations with personal details removed,
scores each sampled answer against a rubric with a reason, groups low scores into themes, records customer
feedback against answers, and produces a weekly improvement list. The service owner decides on each proposal,
and no change is applied by this service. The weekly workflow is a LangGraph graph with that owner gate.
All conversations and labels are synthetic.

## Architecture

```
X-Role header ──> authorize(role, action)   deny by default
LangGraph EvaluationWorkflow (app/agent.py)
  START -> sample (2%, deterministic, PII removed) -> judge (rubric score + reason)
        -> themes (scores below 3 grouped by theme) -> propose (one proposal per theme with 2+ items)
        -> gate: status awaiting_owner_decision -> END
tools.py: sampling, PII removal, agreement with human labels, feedback, proposal decisions
judge.py: rubric (grounded: cites an article; tone: no banned phrase; resolved: not handed off)
llm.py: judge adapter (rubric today; a judge model would plug in here)
aws.py (not used by tests): S3 writes for sampled conversations
Store: MemoryStore (tests) / PostgresStore (compose)
```

The judge only scores. A proposal is stored as `proposed` with `applied: false`; only a `service-owner`
decision changes its status, and even then `applied` stays false because the owning team makes the change.

## Endpoints

Swagger UI: http://localhost:19045/docs (OpenAPI at `/openapi.json`). All routes except health need `X-Role`.

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/health/live`, `/health/ready` | none | probes |
| POST | `/v1/evaluations/runs` | eval-operator | run the weekly workflow up to the owner gate (201) |
| GET | `/v1/samples` | read | sampled conversations (no customer ids, PII removed) |
| GET | `/v1/agreement` | read | judge and human agreement on the 50 labelled items |
| GET | `/v1/themes` | read | low-scoring samples grouped by theme |
| POST | `/v1/feedback` | customer | feedback on an answer; comment masked (201) |
| GET | `/v1/improvements` | read | weekly improvement list |
| POST | `/v1/improvements/{id}/decision` | service-owner | approve or reject (409 once decided) |

Roles: `eval-operator` (run, read), `service-owner` (read, decide), `customer` (feedback), `auditor` (read).
Errors use `{"code", "message"}`.

## MCP tools

`python -m app.mcp_server` (stdio). Each tool takes `role`.

| Tool | Permission | Purpose |
|---|---|---|
| `evaluation.run` | run | run the weekly workflow up to the gate |
| `scores.explain` | read | score and reason for one sample |
| `improvement.decide` | decide | owner decision on a proposal |

## Architecture and flow diagrams

Short forms are below. Full versions are in `docs/`.

```mermaid
flowchart LR
    Client["HTTP client"] --> API["app/main.py routes"]
    Host["MCP host"] --> MCP["app/mcp_server.py tools"]
    API --> Flow["app/agent.py EvaluationWorkflow"]
    MCP --> Flow
    Flow --> Tools["app/tools.py sampling and proposals"]
    Tools --> Store["app/store.py Store"]
```

```mermaid
sequenceDiagram
    participant C as Client
    participant API as app/main.py
    participant F as EvaluationWorkflow
    C->>API: POST /v1/evaluations/runs (eval-operator)
    API->>F: run()
    F-->>API: proposals, awaiting_owner_decision
    API-->>C: 201 RunOut
    C->>API: POST /v1/improvements/{id}/decision (service-owner)
    API-->>C: 200 ProposalOut, applied false
```

```mermaid
stateDiagram-v2
    [*] --> sample
    sample --> judge
    judge --> themes
    themes --> propose
    propose --> gate
    gate --> [*]: awaiting_owner_decision
```

```mermaid
sequenceDiagram
    participant Host as MCP host
    participant Srv as app/mcp_server.py
    participant T as app/tools.py
    Host->>Srv: improvement.decide (role, proposal_id, decision)
    Srv->>T: decide_proposal, authorize(decide)
    T-->>Srv: updated proposal or PermissionError
    Srv-->>Host: proposal or tool error
```

- [Architecture](docs/architecture.md)
- [Request flow](docs/request-flow.md)
- [Agentic flow](docs/agentic-flow.md)
- [MCP and agent invocations](docs/mcp-agent-invocations.md)

## Run with Docker Compose

```
docker compose up --build
curl -X POST -H 'X-Role: eval-operator' http://localhost:19045/v1/evaluations/runs
curl -H 'X-Role: auditor' http://localhost:19045/v1/agreement
```

Postgres (pgvector image; no vector columns are needed) listens on port 25045. The demo database
password in `docker-compose.yml` is local only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured: **26 passed**. Line coverage of `app/`: **89%** overall; **92%** excluding `app/aws.py`
(AWS adapter, excluded by convention; no unit tests).

Acceptance criteria covered by tests:
- PII removal is tested on seeded data, zero leaks (`test_pii_removal_leaves_zero_leaks_on_seeded_data`, all 1,400 seeded conversations)
- judge scores agree with human scores for at least 80% of 50 samples (`test_agreement_is_at_least_80_percent_on_fifty_labels`).
  The human labels are synthetic: 41 of 50 match the judge within one point, by construction.
- improvement list is generated (`test_weekly_workflow_stops_at_owner_gate_and_lists_improvements`); the weekly schedule is not tested
- no change is applied without owner approval (`test_no_change_is_applied_without_owner_approval`, `test_owner_decision_after_run_changes_only_the_record`)
- safety: a decided proposal is never reset by a later run; feedback comments are masked; customers cannot run evaluations

## Docker verification (measured)

- `GET /health/live` returned `{"status":"ok"}`.
- `POST /v1/evaluations/runs` (eval-operator) returned 201: 17 sampled conversations (2% of the seeded week), 17 scores, themes `billing` (2) and `outage` (1), 1 proposal, status `awaiting_owner_decision`.
- `GET /v1/agreement` (auditor) returned 50 labelled, agreement 0.82.
- `POST /v1/feedback` (customer) returned 201, and the e-mail in the comment was masked to `[removed-email]`.
- `GET /v1/improvements` (auditor) returned `IMP-billing` with `status: proposed` and `applied: false`.

## Not exercised

- `app/aws.py`: S3 writes for sampled conversations are not called by tests (no AWS credentials).
- Amazon Bedrock (judge and summary models) and Bedrock Evaluations: the judge is the rubric, so no model judges anything here.
- Amazon QuickSight dashboard, AWS Lambda (weekly job) and EventBridge schedule are not configured. The weekly schedule is not tested.
- Judge agreement with real human reviewers on real conversations (the labels here are synthetic).
- Load and PII detection beyond e-mail addresses and phone-like numbers (a real PII service would be needed).
