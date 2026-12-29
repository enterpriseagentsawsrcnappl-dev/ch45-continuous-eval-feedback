# Request Flow: Weekly Run and Owner Decision

This sequence follows two calls. The run at `POST /v1/evaluations/runs` executes the LangGraph workflow from sampling through proposals and stops at the owner gate, so nothing is applied. The owner decision at `POST /v1/improvements/{id}/decision` records approve or reject on the proposal, sets `applied` to false, and returns 409 if the proposal was already decided. A caller without the `run` or `decide` action gets 403 before any work happens.

```mermaid
sequenceDiagram
    participant Client as HTTP client
    participant API as app/main.py
    participant Flow as EvaluationWorkflow
    participant Tools as app/tools.py
    participant Store as Store
    Client->>API: POST /v1/evaluations/runs (eval-operator)
    API->>API: require("run") calls authorize
    API->>Flow: run()
    Flow->>Tools: sample_conversations (2%, PII removed)
    Flow->>Tools: judge_samples (rubric score and reason)
    Flow->>Tools: group_themes, propose_improvements
    Tools->>Store: put proposal records with status proposed
    Flow-->>API: status awaiting_owner_decision
    API-->>Client: 201 RunOut
    Client->>API: POST /v1/improvements/IMP-billing/decision (service-owner)
    alt role lacks decide
        API-->>Client: 403 forbidden
    else allowed
        API->>Tools: decide_proposal (authorize decide)
        alt already decided
            Tools-->>API: ValueError
            API-->>Client: 409 already_decided
        else proposed
            Tools->>Store: put proposal with approved or rejected, applied false
            API-->>Client: 200 ProposalOut
        end
    end
```
