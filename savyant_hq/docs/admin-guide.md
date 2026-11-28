# Administrator guide

## Roles

| Role | Can |
|---|---|
| HQ Administrator | Everything: settings, API keys, agents and prompts, knowledge base, Run Now |
| HQ Approver | Read all; approve, reject, request revision, send / mark as sent; edit prospects |
| HQ Sales User | Read leads, intelligence and drafts; edit draft content before approval |
| HQ Viewer | Read only |

System Manager has the same rights as HQ Administrator. Every check runs on the server (`savyant_hq/permissions.py`, DocType permissions and the draft methods), not only in the browser.

## Architecture

```
savyant_hq/
  agents/          base.py (budget, retries, logging, schema checks), one class per agent, prompts.py, tools.py
  orchestration/   orchestrator.py (stages, runs), task_manager.py, workflow_manager.py, agent_registry.py
  ai/              anthropic_client.py (official SDK), model_manager.py, cost_manager.py, token_tracker.py
  research/        website_research.py, web_search.py (provider adapters), companies_house.py, opencorporates.py, evidence_manager.py
  sales/           qualification.py, lead_scoring.py, outreach_generator.py, duplicate_detection.py
  integrations/    erpnext_crm.py, email_integration.py
  monitoring/      analytics.py, performance_tracker.py, agent_monitor.py, daily_report.py
  api.py           endpoints for the desk pages
```

**Workflow.** Each run goes through these stages in order:

1. budget check
2. Agent 1 discovers companies, region by region
3. duplicate check
4. Agent 1 rework requests are applied
5. Agent 2 qualifies
6. Agent 3 scores and drafts
7. auxiliary agents run (follow-ups, replies)
8. Agent 4 reviews, and Agent 3 revises (bounded)
9. drafts go to the human approval queue
10. ERPNext CRM sync
11. Agent 5 monitors and writes the brief

The pipeline is **state-based**: each stage picks up the records waiting for it. A failed task never restarts the whole run, and the next run continues where the last one stopped. If a run makes no progress for 6 hours, it is marked Failed. Runs never overlap.

## Data model

- HQ Prospect (+ Evidence), HQ Company Intelligence, HQ Contact, HQ Lead Score
- HQ Outreach Draft, HQ Review, HQ Human Approval, HQ Reply
- HQ Run, HQ Agent Task, HQ Agent Log, HQ Agent Performance, HQ Daily Brief
- HQ Agent, HQ Settings (+ Model Price), HQ Knowledge Item

Change tracking is on for settings, agents, prospects, drafts, approvals and knowledge items.

## ERPNext CRM

Qualified, scored HOT or WARM prospects create or update one ERPNext **Lead**:

- Linked through the custom field `hq_prospect`, with UTM Source "Savyant HQ".
- The score, priority, buying signal and current ERP are stored in custom fields.
- Duplicates are matched by prospect, email, or company + website.

Without ERPNext, this step is skipped.

## Running tests

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app savyant_hq
```

The tests cover:

- the full pipeline with mocked Claude
- the qualification rules
- the no-guessed-emails rule
- scoring
- the review and revision loop
- the budget stop
- Agent 5 monitoring and rework
- role checks
- API key exposure
- Dry Run and manual sending
- Do Not Contact
- CRM duplicates
- LinkedIn blocking
- fallback echo rules

Every write is rolled back after each test.

## Operations

- **Services.** Scheduler on, plus a worker on the `long` queue.
- **Run Now.** Starts a full or test run (HQ Administrator only).
- **Run history.** HQ Run shows totals, tokens, cost, errors and whether the budget stopped the run.
- **Quality control.** Agent 5 may queue up to 5 rework tasks per day. They run at the start of the next run.
