# Agents, prompts, tools and schemas

Each agent is an **HQ Agent** record. It holds:

- a code (AGENT-1 … AGENT-5)
- a role and description
- a system prompt (Markdown)
- its enabled tools
- a model tier or model override, effort, max tokens and retry limit
- an **input schema** and an **output schema** (JSON Schema)

Only HQ Administrators can edit agents. Every edit is tracked.

## How a task runs

1. The orchestrator (`orchestration/orchestrator.py`) picks the records waiting for an agent and calls that agent's class: `agents/lead_hunter.py`, `lead_qualifier.py`, `vp_sales.py`, `senior_reviewer.py`, `sales_director.py`.
2. The task input is validated against the input schema. The system prompt is built from the shared global rules, the agent's prompt, and values from HQ Settings: `{icp}`, `{weights}`, `{tone}`, `{knowledge_base}`, `{review_threshold}` …
3. Claude works with only the agent's tools, then calls `submit_result`. The result must match the output schema. If it does not, Claude gets the validation errors and tries again.
4. Python code saves the result and applies the hard rules (below). A prompt cannot override them.

Every LLM turn, tool call and tool result is written to **HQ Agent Log**, which feeds the live views and the replay. Tokens, cost, duration and retries are written to **HQ Agent Task**.

## Rules enforced in code, not in prompts

| Rule | Where |
|---|---|
| QUALIFIED needs two independent domains, an official website and buying-signal evidence | `sales/qualification.py`, `HQ Prospect.validate` |
| Employee count above the maximum → REJECTED; unknown size → NEEDS MORE INFORMATION + manual review | `sales/qualification.py` |
| An email is saved only if it is printed on the cited page (the page is re-opened) | `sales/qualification.py`, `research/website_research.py` |
| Each score component is capped at its weight; total and priority are computed | `sales/lead_scoring.py` |
| Email sources must come from the prospect's recorded evidence | `sales/outreach_generator.py` |
| Agent 4 can only make a verdict stricter (threshold, unsupported claims, critical issues) | `agents/senior_reviewer.py` |
| Bounded revisions, then manual review | `agents/senior_reviewer.py`, orchestrator |
| Daily budget before every task and retry | `ai/cost_manager.py`, `agents/base.py` |
| Agent 5 cannot change prompts, ICP, scoring or settings (it has no such tool) | `agents/sales_director.py` |
| No sending without a person; none in Dry Run | `HQ Outreach Draft`, `integrations/email_integration.py` |

## Changing a prompt

1. Edit the agent's System Prompt and save.
2. Run **Run Now › Test run** with 2 items per stage.
3. Open **HQ Agent Task** to check each task's input, output and errors, and **HQ Agent Log** for the step-by-step trace.

Keep the `submit_result` instruction in the prompt. If you change an output schema, the agent's Python class must still find the fields it reads.

Restore the shipped prompts: `bench --site <site> execute savyant_hq.install.reset_agents`.

## Adding a tool or an agent

- **Tool.** Add a `@tool(...)` function in `agents/tools.py` and list it on the agent.
- **Agent.** Add a class (subclass `agents/base.py:BaseAgent`) and an entry in `agents/prompts.py:AGENTS`. Register it in `orchestration/agent_registry.py`, then add a stage function in the orchestrator. No other agent changes.
