# Configuration (HQ Settings)

Only **HQ Administrator** and **System Manager** can open or change HQ Settings. Every change is tracked.

## General

| Setting | Default | Notes |
|---|---|---|
| Dry Run | ON | No email can be sent. Agents still research, qualify, score, draft, review and report. |
| Enable Daily Run / Daily Run Time | off / 07:00 | Site time zone. The scheduler checks every 10 minutes. Runs never overlap. |
| Daily Qualified Lead Target | 10 | Agent 1 discovers about 2.5 candidates per missing qualified lead. Discovery stops once the target is reached. |
| Max Candidates per Region per Run | 12 | Upper bound for Agent 1 per region. |
| Max Items per Stage per Run | 25 | Upper bound for each stage. |
| Test Batch Limit | empty | When set, every stage handles at most this many items. |
| Duplicate Check, Two-Source Verification, Automatic Email Sending Disabled | fixed | Shown for transparency; they cannot be switched off. |

## Claude AI

- **Models.** Advanced, Default and Fast. Every agent has a model tier, and you can also set a model on one agent (Model Override). No model name is hard-coded in the code.
  - Shipped defaults: `claude-opus-5-5` (Advanced: VP of Sales, Senior Reviewer), `claude-sonnet-5-5` (Default), `claude-haiku-5-5` (Fast).
- **Refusal fallback.** When a model declines a request, the API retries it on a fallback model in the same call. Supported models only.
- **Retry limit.** Transient API errors are retried. Each retry passes the budget check again.
- **Budget.** The daily budget is checked before every AI task and every retry. Once it is reached, no new AI task starts. A task already running may finish, with a hard stop at 125% of the budget.
- **Model Prices.** USD per million tokens per model. Keep this table current: cost tracking, the budget and the reports use it.

## Research Sources

- Web search provider: Claude Web Search (default), Brave Search, SerpAPI or Disabled. Adapters live in `research/web_search.py`.
- Companies House API key (UK), OpenCorporates token (other regions). See [API setup](api-setup.md).
- robots.txt is always respected, and LinkedIn is never fetched.

## ICP & Scoring

- Regions, maximum employee count (100), target industries, ICP description. The ICP description may use `{max_employees}`.
- **Lead score weights** must add up to 100. Defaults: buying intent 25, ICP fit 20, migration 15, size & growth 10, decision maker 10, signal strength 10, evidence quality 10.
- **Priority bands:** HOT at 80 and above, WARM at 60 and above, LOW PRIORITY at 40 and above, below that REJECT / NURTURE. Outreach is drafted only for HOT and WARM leads at or above the minimum score.

## Outreach & Review

- Sender company, name and title, company pitch, outreach tone.
- **Agent 4 Approval Threshold** (75) and **Max Revisions per Draft** (2). After the limit, a draft goes to a person as Manual Review.
- Outgoing Email Account and footer, used only when a person clicks **Send Email** with Dry Run OFF.

## Knowledge Base (HQ Knowledge Item)

Agents 3 and 4 may state only what the **active** knowledge items say about Savyant Systems. Add the company profile, team, certifications and case studies, then tick **Active**. The placeholder items ship inactive.

## Morning Brief

Recipients for the daily brief email. This is an internal report, not prospect outreach.
