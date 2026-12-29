# Agentic Flow: Weekly Evaluation Workflow

This state diagram shows the LangGraph `EvaluationWorkflow` in `app/agent.py`. The graph is linear: it samples conversations, judges each one with the rubric, groups low scores into themes, proposes one improvement per theme with at least two items, and stops at the owner gate. The gate node sets the status to `awaiting_owner_decision` and ends the run, so no proposal is applied by the workflow.

```mermaid
stateDiagram-v2
    [*] --> sample
    sample --> judge: 2 percent of conversations, PII removed
    judge --> themes: rubric score and reason
    themes --> propose: scores below 3 grouped by theme
    propose --> gate: one proposal per theme with 2 or more items
    gate --> [*]: status awaiting_owner_decision
```
