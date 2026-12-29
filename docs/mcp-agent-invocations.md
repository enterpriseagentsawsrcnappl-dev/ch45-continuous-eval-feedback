# MCP and Agent Invocations

This sequence shows how an MCP host calls the three tools in `app/mcp_server.py`. Each tool runs `authorize` from `app/tools.py` before it reads or writes: `evaluation.run` needs `run`, `scores.explain` needs `read`, and `improvement.decide` needs `decide`. The owner decision leaves `applied` as false, so an MCP call records the decision but changes nothing outside the service.

```mermaid
sequenceDiagram
    participant Host as "MCP host"
    participant Srv as "app/mcp_server.py FastMCP"
    participant Tools as "app/tools.py"
    participant Flow as "EvaluationWorkflow"
    participant Store as "Store"
    Host->>Srv: evaluation.run (role)
    Srv->>Tools: authorize(role, run)
    alt role lacks run
        Srv-->>Host: tool error
    else allowed
        Srv->>Flow: run()
        Flow->>Store: samples, scores and proposal records
        Srv-->>Host: status awaiting_owner_decision
    end
    Host->>Srv: scores.explain (role, sample_id)
    Srv->>Tools: authorize(role, read), explain score
    Srv-->>Host: score and reason
    Host->>Srv: improvement.decide (role, proposal_id, decision)
    Srv->>Tools: decide_proposal, authorize(role, decide)
    alt role lacks decide
        Tools-->>Srv: PermissionError
        Srv-->>Host: tool error
    else allowed
        Tools->>Store: put proposal with applied false
        Srv-->>Host: updated proposal
    end
```
