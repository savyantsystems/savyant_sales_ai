# Savyant HQ: AI Sales Department on Frappe

Savyant HQ is a Frappe v16 app in which five Claude agents work like a B2B sales team. They discover companies with genuine ERP buying signals in India, the UK, Europe and the UAE. Then they verify and qualify each company, score and rank it, and write a personalised first email. A second agent reviews every email independently, and a director agent monitors the team and writes a daily brief.

**Nothing is ever sent automatically.** Every message waits in Savyant HQ until a person approves it and then sends it, or marks it as sent.

| # | Agent | What it does |
|---|---|---|
| 1 | Lead Hunter | Finds companies with evidenced ERP buying signals (hiring, expansion, migration, ERPNext intent, digital transformation) |
| 2 | Lead Qualifier | Verifies each company on two independent domains; QUALIFIED / REJECTED / NEEDS MORE INFORMATION |
| 3 | VP of Sales | 100-point lead score, conversion estimate, sales intelligence report, personalised email |
| 4 | Senior Sales Reviewer | Independent 100-point email review: approve, request revision, or reject |
| 5 | AI Sales Director | Orchestration oversight, quality findings, rework requests, morning brief |

Follow-up Manager, Reply Classifier and Meeting Scheduler are kept as auxiliary agents. Their drafts also go through Agent 4 and human approval.

**AI engines.** Choose one in HQ Settings › AI Provider:

- **Anthropic Claude** (default). Uses the official `anthropic` SDK.
- **Google Gemini.** Uses the REST API with function calling; web search goes through Google Search grounding.
- **Simulation Mode.** Runs the whole pipeline with clearly labelled sample data: `[SIM]` companies and `.example` addresses. It makes no API calls and costs nothing, so it is useful for demos and for trying the workflow. **Delete Simulation Data** removes the sample data.

## Documentation

| Guide | For |
|---|---|
| [Installation](savyant_hq/docs/installation.md) | Installing the app and its dependencies |
| [Configuration](savyant_hq/docs/configuration.md) | HQ Settings: models, budget, ICP, scoring, review, regions |
| [API setup](savyant_hq/docs/api-setup.md) | Anthropic, Companies House, OpenCorporates, search providers, email |
| [Agent prompts](savyant_hq/docs/agent-prompts.md) | How agents, prompts, tools and schemas work and how to change them |
| [User guide](savyant_hq/docs/user-guide.md) | Daily use: dashboard, leads, approvals |
| [Administrator guide](savyant_hq/docs/admin-guide.md) | Roles, architecture, safety rules, operations, tests |
| [Troubleshooting](savyant_hq/docs/troubleshooting.md) | Common problems |

## Quick start

```bash
bench get-app https://github.com/savyantsystems/savyant_sales_ai.git
bench --site <site> install-app savyant_hq
bench --site <site> migrate
```

1. Open **HQ Settings**: choose the AI provider and add its API key, then press **Test AI Connection**. Check the models, budget, regions and ICP. Without a key, turn on **Simulation Mode** to try the workflow.
2. Give people the roles **HQ Administrator**, **HQ Approver**, **HQ Sales User** or **HQ Viewer**.
3. Open **HQ Overview**, choose **Run Now**, then **Small run** with one region and 2 items per stage.
4. Review the results in **Outreach Drafts**. **Dry Run** stays ON until you switch it off.

License: MIT
