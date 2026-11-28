# User guide

Open the **Savyant HQ** tile, or go to `/desk/savyant-hq`.

## Screens

| Screen | Use it to |
|---|---|
| **HQ Overview** | See the daily target, discovered / qualified / hot / warm leads, drafts waiting, spend, the funnel, regions, ERP opportunities, industries and agent performance |
| **AI Agent Map** | See the five agents in workflow order with live status, current task, last run, waiting items, errors and tokens; replay any run |
| **Office (3D)** | The same team as a 3D office; click an agent or the wall screen |
| **Live Activity** | Business events as they happen ("Lead Qualifier qualified …") |
| **Lead Discovery** (HQ Prospect list) | Filter by region, country, industry, buying signal, ERP category, discovery date, source and qualification status |
| **Company Intelligence** | Full research for a prospect: evidence URLs, employees, ERP, business analysis, sales report |
| **HQ Lead Ranking** (report) | Sort and filter by lead score, conversion estimate, priority, buying intent, ERP opportunity; see the recommended action |
| **Outreach Drafts** | The review workspace: read, edit, approve, reject, request revision, send, or mark as sent |
| **HQ Agent Performance Report** | Tasks, success and failure rate, time, tokens, cost and quality per agent per day |
| **HQ Sales Funnel / HQ Pipeline Analytics** | Discovered → Verified → Qualified → Scored → Draft → Reviewed → Human Approved → Manually Sent; regional, ERP and industry breakdowns |

## Approving outreach (HQ Approver)

1. Open **Outreach Drafts**. The queue shows drafts that Agent 4 approved, plus drafts marked **Manual Review**: Agent 4 could not approve those within the revision limit, so read them carefully.
2. Read the email next to the reasons for it: the personalisation reason, the buying signal, the cited sources, and Agent 4's score and feedback.
3. Choose one action:
   - **Save edits.** Change the subject or body. HQ Sales Users can also do this.
   - **Approve for human sending.** This only marks the draft as approved. Nothing is sent.
   - **Request revision.** Write what should change. Agent 3 rewrites the draft and Agent 4 reviews it again.
   - **Reject.** Give a reason.
4. For an approved draft, choose one:
   - **Send email now.** Available only when Dry Run is OFF.
   - **Mark as Sent.** A status update for a message you sent yourself, for example on LinkedIn. Nothing is sent.

An approved draft is never counted as sent. A prospect marked **Do Not Contact** cannot be approved or sent to, and its open drafts are rejected.

## Reading scores

- **Lead score** is out of 100, using the configured weights. Bands: **HOT** ≥ 80, **WARM** ≥ 60, **LOW PRIORITY** ≥ 40.
- **Conversion probability** is an AI estimate with a confidence level, reasons and risks. It is not a measured probability.
