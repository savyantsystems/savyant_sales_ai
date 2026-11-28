# API setup

All keys are stored in Frappe **Password** fields (encrypted). They are never sent to the browser, never returned by Savyant HQ endpoints, and are redacted from logs.

| Service | Needed for | Where to get it | Field |
|---|---|---|---|
| Anthropic Claude API | All five agents (AI Provider = Anthropic Claude) | console.anthropic.com, API keys | HQ Settings › AI Provider › Anthropic API Key |
| Google Gemini API | All five agents (AI Provider = Google Gemini); Google Search grounding for web search | aistudio.google.com, Get API key | HQ Settings › AI Provider › Gemini API Key |
| Companies House | UK registry search and officers | developer.company-information.service.gov.uk (free) | Research Sources › Companies House API Key |
| OpenCorporates | India / Europe / UAE registries | opencorporates.com API | Research Sources › OpenCorporates API Token |
| Brave Search or SerpAPI | Only if you do not use Claude Web Search | the provider's dashboard | Research Sources › Search Provider API Key |
| Email Account | Sending approved emails by hand (Dry Run OFF) | Frappe Email Account (SMTP / IMAP) | Outreach & Review › Outgoing Email Account |

## What works without which key

- **No Anthropic key:** no agent runs. Each task fails with "Anthropic API key is not set", and the morning brief is still produced without AI.
- **No Companies House or OpenCorporates key:** those tools return an error to the agent, and it continues with web search and websites.
- **Search provider Disabled:** agents work only from registries and the pages they open.
- **No Email Account:** use **Mark as Sent** after sending from your own mailbox.

## Incoming replies

Enable incoming mail on the Email Account. Prospect replies become `Communication` records, and Savyant HQ turns them into **HQ Reply** records for the Reply Classifier. An unsubscribe request sets **Do Not Contact** and rejects every open draft for that prospect.

## Testing without spending

The automated tests replace Claude, page fetching and email with mocks (`savyant_hq/tests/fakes.py`), so they use no API budget. For a first live test, use **Run Now › Test run** with one region and 2 items per stage, and a small daily budget.

## Checking a key

Use **HQ Settings › Test AI Connection**:

- For Gemini, it sends a one-token request to each configured model, because model lists can include models that no longer answer for new keys.
- For Claude, it lists the models the key can use.

Notes for the Gemini free tier:

- Some models can be overloaded (HTTP 503). Runs retry these errors on their own.
- Google Search grounding may have no free quota. When the quota is used up, agents are told that search is unavailable and work from registries and company websites instead.

## Trying without any key

Turn on **Simulation Mode** (HQ Settings › General). Every run then uses labelled sample data instead of an AI provider.
