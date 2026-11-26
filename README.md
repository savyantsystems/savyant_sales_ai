# Savyant HQ: 11 AI Agents on Frappe

Ek Frappe app jisme Claude se chalne wale 11 AI agents ek team ki tarah kaam karte hain. Ye companies dhoondhte hain, buying signal research karte hain, har lead ko **2 independent sources** se verify karte hain, score karte hain, decision maker dhoondhte hain, outreach drafts likhte hain, follow-up aur replies handle karte hain, aur subah ka brief banate hain.

**Approval ke bina kuch bhi bahar nahi jaata.** Har message pehle `HQ Outreach Draft` mein "Pending Approval" status mein aata hai.

Regions: India, UK, Europe, UAE (Dubai) · LLM: Claude API · Frappe v15 / v16

---

## 1. Installation

```bash
cd ~/frappe-bench
# zip ko apps/ folder mein extract karo, ya git repo bana kar:
bench get-app /path/to/savyant_hq
bench --site yoursite.local install-app savyant_hq
bench --site yoursite.local migrate
bench restart
```

Scheduler on hona chahiye, aur `long` queue ka worker chalna chahiye (production setup mein default hota hai):

```bash
bench --site yoursite.local enable-scheduler
```

ERPNext optional hai. Agar installed hai, to **CRM Sync** agent qualified prospects ke liye ERPNext **Lead** bana deta hai.

## 2. Setup (HQ Settings)

`/app/hq-settings` kholo:

| Section | Kya bharna hai |
|---|---|
| Claude API | Anthropic API key (console.anthropic.com se). Models default se set hain. |
| Budget | Daily Budget (USD). Default $10. Itna kharcha hone par pipeline nayi LLM calls rok deti hai. |
| Your Company & ICP | Company pitch, sender naam/title, meeting availability ya booking link, aur ICP (kaun si companies chahiye). |
| Regions & Volume | Kaun se regions, har run mein kitni nayi companies, minimum fit score. |
| Data Sources | **Companies House API key** (UK, free: developer.company-information.service.gov.uk). **OpenCorporates token** (India / Europe / UAE registries, optional). Claude ka web search sab regions ke liye kaam karta hai. |
| Outreach | Outgoing Email Account, follow-up gap (days), max follow-ups. |
| Morning Brief | Kisko brief email karna hai. |

Phir users ko **HQ Approver** role do (jo drafts approve karenge).

**Dry Run shuru mein ON rehta hai.** Agents sab kaam karte hain aur drafts bante hain, lekin approved email send nahi hota. Jab drafts ki quality par bharosa ho jaye, tab OFF karo.

## 3. Chalana

- **Run Now**: HQ Settings ya Agent Map par button.
- **Daily run**: "Enable Daily Run" tick karo aur time set karo (site ke System Settings time zone mein).
- **Agent Map**: `/app/hq-agent-map` par saare agents, unke tools, live activity, aur kisi bhi run ka ~1 minute ka sped-up **replay** dikhta hai.

## 4. Pipeline (11 agents, is order mein)

| # | Agent | Kaam | Model |
|---|---|---|---|
| 1 | Lead Finder | Har region mein ICP-fit nayi companies dhoondhta hai | Default |
| 2 | Lead Researcher | Buying signal (hiring, expansion, compliance, legacy system) aur evidence | Default |
| 3 | Lead Verifier | Strict check: **2 alag domains** se evidence ke bina Verified nahi | Default |
| 4 | Lead Scorer | ICP ke against 0–100 score | Fast |
| 5 | Contact Finder | Decision maker; email sirf tab jab source page par published ho | Default |
| 6 | CRM Sync | ERPNext Lead banata hai (rule-based, AI cost zero) | — |
| 7 | Outreach Writer | Personalised first message → approval | Default |
| 8 | Follow-up Manager | Reply na aaye to follow-up → approval | Default |
| 9 | Reply Classifier | Inbound reply: Interested / Question / Not Interested / Unsubscribe… | Fast |
| 10 | Meeting Scheduler | Interested logon ko meeting slots wala reply → approval | Default |
| 11 | Reporter | Morning brief (save + email) | Fast |

Prospect status flow: `New → Researched → Verified → Contacted → Replied / Interested → Meeting → Converted` (ya `Rejected`, `Unqualified`, `No Response`, `Not Interested`).

## 5. Hard rules (code mein enforce, sirf prompt mein nahi)

1. **2-source rule**: `HQ Prospect.validate()` kisi ko bhi (agent ya insaan) 2 independent domains ke bina Verified tick nahi karne deta.
2. **Approval**: Draft ka status sirf Approve / Reject buttons se badalta hai; approve ke baad body edit nahi ho sakti. Sirf HQ Approver ya System Manager approve kar sakte hain.
3. **No guessed emails**: `set_contact` source page dobara kholta hai; email page par nahi mila to drop kar deta hai.
4. **Unsubscribe**: Reply mein unsubscribe aaya to prospect `Do Not Contact` ho jata hai aur pending drafts reject ho jaate hain.
5. **Budget**: Daily limit par pipeline ruk jaati hai (Reporter phir bhi brief bhejta hai).
6. **Tool allow-list**: Har agent sirf apne `tools` field wale tools use kar sakta hai.
7. **Safe fetching**: `fetch_url` internal / private network addresses block karta hai.

## 6. DocTypes

| DocType | Kaam |
|---|---|
| HQ Settings | Saari configuration (Single) |
| HQ Agent | Agent ka naam, role, tools, model tier, system prompt (form se edit kar sakte ho) |
| HQ Run | Ek pipeline run: status, tokens, cost |
| HQ Agent Task | Ek agent ka ek kaam: input, output, error, cost |
| HQ Agent Log | Har LLM step / tool call (live map aur replay isi se) |
| HQ Prospect (+ Evidence) | Company, signal, score, contact, sources |
| HQ Outreach Draft | Message jo approval ka wait karta hai |
| HQ Reply | Prospect ka inbound reply (Communication se automatic) |
| HQ Daily Brief | Morning brief |

## 7. Customise karna

- **Prompts**: `HQ Agent` form mein edit karo. Original prompts wapas chahiye to:
  `bench --site yoursite.local execute savyant_hq.install.reset_agents`
- **Naya tool**: `savyant_hq/engine/tools.py` mein `@tool(...)` function likho, phir agent ke `tools` field mein naam jodo.
- **Naya agent**: `engine/prompts.py` ke `AGENTS` mein entry, `HQ Agent.role_key` options mein key, aur `engine/pipeline.py` ke `STAGES` mein stage function.
- Kisi agent ko band karna ho to `HQ Agent` mein **Enabled** untick karo.

## 8. Replies kaise pakde jaate hain

Outgoing Email Account mein **incoming** bhi enable karo (IMAP). Jab prospect reply karta hai, Frappe ek `Communication` banata hai; app use `HQ Reply` mein badal kar Reply Classifier ko turant chala deta hai.

## 9. Compliance notes

- LinkedIn scraping nahi hoti. LinkedIn messages approve hone ke baad aap khud bhejte ho ("Copy Message" → "Mark as Sent").
- Sirf public business data use hota hai. Har email mein unsubscribe line jaati hai.
- UK/EU (GDPR, PECR), UAE (PDPL) aur India (DPDP Act 2023) ke rules apne legal advisor se confirm karo, khaas kar B2B cold email ke liye.

## 10. Pehli baar test karne ka tarika

1. Dev site par install karo, Dry Run ON rakho.
2. Leads per run = 4, sirf ek region ON, budget $2.
3. Run Now → Agent Map par dekho → HQ Prospect, HQ Agent Task (errors), HQ Outreach Draft check karo.
4. Prompts tune karo, phir volume badhao.
