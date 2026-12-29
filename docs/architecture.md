# Architecture: Continuous Evaluation and Feedback Loop

This diagram shows the FastAPI routes in `app/main.py` and the MCP server in `app/mcp_server.py`, which both run the LangGraph `EvaluationWorkflow` in `app/agent.py` and share the sampling, PII removal, feedback and proposal rules in `app/tools.py`. The rubric judge in `app/judge.py` only scores, and `app/llm.py` wraps it as the judge adapter. The S3 writes in `app/aws.py` are an AWS stand-in that no test calls, so the offline store holds the sampled data.

```mermaid
flowchart LR
    Client["HTTP client (X-Role header)"] --> API["app/main.py FastAPI routes"]
    MCPHost["MCP host (stdio)"] --> MCP["app/mcp_server.py FastMCP tools"]
    API --> Workflow["app/agent.py EvaluationWorkflow (LangGraph)"]
    MCP --> Workflow
    API --> Tools["app/tools.py sampling, feedback, proposals"]
    MCP --> Tools
    Workflow --> Tools
    Workflow --> Judge["app/llm.py RubricJudge over app/judge.py"]
    Tools --> Store["app/store.py Store (MemoryStore or PostgresStore)"]
    Seed["app/seed.py synthetic conversations and labels"] --> Store
    Tools -. "AWS stand-in, not called" .-> AWS["app/aws.py S3 writes for samples"]
```
