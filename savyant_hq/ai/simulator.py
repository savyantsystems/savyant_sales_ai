"""Simulation mode: a stand-in for the Claude API so the whole pipeline can be tried without API credit.

It answers each agent with schema-valid, clearly fictional sample data:
- company names start with "[SIM]"
- every website, source page and email uses the reserved `.example` domain (it can never be a real site or inbox)
- token usage and cost are zero, and nothing is fetched from the internet

The orchestration, the hard rules (two-source check, size limit, review threshold, human approval) and the
screens all run for real on this data. Delete it with HQ Settings > Delete Simulation Data.
"""

import json
import random
import re
import time

import frappe

SIM_PREFIX = "[SIM] "

COMPANIES = {
	"UK": [
		("Northwind Fabrication Ltd", "Leeds", "Manufacturing", "Metal fabrication"),
		("Bramley Packaging Ltd", "Bradford", "Manufacturing", "Plastic packaging"),
		("Calder Valley Foods Ltd", "Halifax", "FMCG", "Food processing"),
		("Ashdown Electricals Ltd", "Crawley", "Wholesale", "Electrical wholesale"),
		("Pennine Wholesale Ltd", "Manchester", "Wholesale", "Industrial supplies"),
		("Severn Logistics Ltd", "Bristol", "Logistics", "Contract logistics"),
	],
	"India": [
		("Shakti Polymers Pvt Ltd", "Ahmedabad", "Manufacturing", "Plastic moulding"),
		("Narmada Agro Foods Pvt Ltd", "Vadodara", "FMCG", "Packaged foods"),
		("Vedant Auto Components Pvt Ltd", "Pune", "Manufacturing", "Auto components"),
		("Sahyadri Distributors", "Nashik", "Trading", "FMCG distribution"),
		("Kaveri Engineering Works", "Coimbatore", "Manufacturing", "Pumps and valves"),
		("Indus Pharma Traders", "Mumbai", "Trading", "Pharma distribution"),
	],
	"Europe": [
		("Rijnmond Trading BV", "Rotterdam", "Trading", "Industrial trading"),
		("Alpenblick Maschinenbau GmbH", "Augsburg", "Manufacturing", "Machine building"),
		("Lumen Nordic AB", "Gothenburg", "Wholesale", "Lighting wholesale"),
		("Garonne Emballage SAS", "Toulouse", "Manufacturing", "Packaging"),
	],
	"UAE": [
		("Al Noor General Trading LLC", "Dubai", "Trading", "General trading"),
		("Gulf Crest Foodstuff Trading LLC", "Dubai", "FMCG", "Food distribution"),
		("Jebel Steel Fabrication FZE", "Jebel Ali", "Manufacturing", "Steel fabrication"),
		("Desert Rose Logistics LLC", "Dubai", "Logistics", "Freight and warehousing"),
	],
}
COUNTRY = {"UK": "United Kingdom", "India": "India", "UAE": "United Arab Emirates"}
EU_COUNTRY = {"Rotterdam": "Netherlands", "Augsburg": "Germany", "Gothenburg": "Sweden", "Toulouse": "France"}
SIGNALS = [
	("Hiring an ERP Implementation Manager", "ERP Hiring", "New ERP Implementation", "careers/erp-manager", "Unknown"),
	("Opened a second warehouse this year", "Warehouse & Operational Expansion", "Excel / Manual Operations", "news/new-warehouse", "Possible"),
	("Replacing Tally with a cloud ERP", "ERP Migration", "Accounting / Tally-Based Operations", "news/erp-project", "Yes"),
	("Looking for an ERPNext partner", "ERPNext-Specific Intent", "ERPNext-Specific Requirement", "tenders/erpnext", "Yes"),
	("Automating inventory and accounting", "Digital Transformation", "ERP Integration / Customization", "blog/digital-roadmap", "Possible"),
]
PEOPLE = [("Priya Sharma", "Operations Director"), ("James Whitfield", "Managing Director"), ("Ahmed Rahman", "CFO"), ("Elena Novak", "COO"), ("Rohan Mehta", "Founder & CEO"), ("Sarah Collins", "Supply Chain Head")]


def _slug(name):
	return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("pvt", "").replace("ltd", "").replace("llc", "")).strip("-")[:30]


def _input(user_message):
	try:
		return json.loads(user_message.split("Task input (JSON):", 1)[1])
	except Exception:
		return {}


def _role(system):
	m = re.search(r"ROLE: Agent (\d)", system or "")
	return f"AGENT-{m.group(1)}" if m else "AUX"


def _rng(*parts):
	return random.Random("|".join(str(p) for p in parts))


# ---------------------------------------------------------------- per-agent answers


def lead_hunter(inp):
	region = inp.get("region") or "UK"
	n = max(1, int(inp.get("max_companies") or 2))
	known = {k.lower() for k in inp.get("already_known") or []}
	out = []
	for i, (name, city, cat, industry) in enumerate(COMPANIES.get(region, COMPANIES["UK"])):
		full = SIM_PREFIX + name
		if full.lower() in known or frappe.db.exists("HQ Prospect", {"company_name": full}):
			continue
		r = _rng(full)
		label, scat, _erp, path, mig = SIGNALS[(i + len(known)) % len(SIGNALS)]
		site = f"https://{_slug(name)}.example"
		emp = r.choice(["20-50", "30-60", "40-80", "60-90"]) if i % 5 != 4 else "150-200"
		out.append(
			{
				"company_name": full,
				"website": site,
				"country": COUNTRY.get(region) or EU_COUNTRY.get(city, "Germany"),
				"city": city,
				"region": region,
				"industry": industry,
				"industry_category": cat,
				"employee_estimate": emp,
				"employee_source_url": f"https://registry.example/company/{r.randint(10000, 99999)}",
				"buying_signal": label,
				"buying_signal_category": scat,
				"current_erp": "Tally" if scat == "ERP Migration" else "unknown",
				"migration_opportunity": mig,
				"source_url": f"{site}/{path}",
				"research_summary": f"Simulated research: {name.split(' ')[0]} is a {industry.lower()} business in {city}. Public page says: {label.lower()}.",
				"reason": f"{label} suggests an upcoming ERP decision.",
				"sources": [
					{"url": f"{site}/{path}", "source_type": "Company Website", "verifies": "Buying Signal", "claim": label},
					{"url": f"https://jobs-board.example/{_slug(name)}", "source_type": "Job Posting", "verifies": "Buying Signal", "claim": f"Listing related to: {label.lower()}"},
				],
			}
		)
		if len(out) >= n:
			break
	return {"companies": out, "shortfall_note": "" if len(out) >= n else "Simulation sample list for this region is exhausted."}


def lead_qualifier(inp):
	p = frappe.get_doc("HQ Prospect", inp["prospect"])
	r = _rng(p.name, "q")
	site = p.website or f"https://{_slug(p.company_name)}.example"
	slug = re.sub(r"^https?://", "", site).split("/")[0]
	nums = [int(x) for x in re.findall(r"\d+", p.employee_estimate or "")]
	big = bool(nums) and min(nums) > 100
	person, title = PEOPLE[r.randrange(len(PEOPLE))]
	first, last = person.lower().split(" ")[0], person.lower().split(" ")[-1]
	verdict = "REJECTED" if big else ("NEEDS MORE INFORMATION" if r.random() < 0.15 else "QUALIFIED")
	sig = next((s for s in SIGNALS if s[1] == p.buying_signal_category), SIGNALS[0])
	return {
		"qualification": verdict,
		"reasons": "Simulated verification: registry entry and company website confirm the business; the buying signal appears on the company site and a job board."
		+ (" Employee count is above the target." if big else ""),
		"criteria": [
			{"criterion": "Genuine Company", "result": "PASS", "note": "Registry entry (simulated)"},
			{"criterion": "Official Website", "result": "PASS", "note": site},
			{"criterion": "Employee Size", "result": "FAIL" if big else "PASS", "note": p.employee_estimate or "unknown"},
			{"criterion": "Buying Signal", "result": "PASS", "note": p.buying_signal or ""},
			{"criterion": "Decision Maker", "result": "PASS", "note": f"{person}, {title}"},
		],
		"company_status": "Active",
		"official_website": site,
		"employee_estimate": p.employee_estimate or "20-50",
		"employee_count_type": "Estimated",
		"employee_evidence_url": f"https://registry.example/company/{r.randint(10000, 99999)}",
		"industry": p.industry or "",
		"industry_category": p.industry_category or "Other",
		"erp_category": sig[2],
		"current_erp": "Tally" if sig[1] == "ERP Migration" else "unknown",
		"current_erp_evidence_url": f"{site}/news/erp-project" if sig[1] == "ERP Migration" else "",
		"buying_signal_confirmed": True,
		"business_email": f"info@{slug}",
		"business_email_source_url": f"{site}/contact",
		"verification_sources": [
			{"url": f"https://registry.example/company/{r.randint(10000, 99999)}", "source_type": "Registry", "verifies": "Existence", "claim": "Active company (simulated registry)"},
			{"url": f"{site}/about", "source_type": "Company Website", "verifies": "Business Activity", "claim": "Company describes its operations"},
			{"url": f"https://jobs-board.example/{_slug(p.company_name)}", "source_type": "Job Posting", "verifies": "Buying Signal", "claim": p.buying_signal or "Buying signal"},
		],
		"contacts": [
			{
				"name": person,
				"designation": title,
				"department": "Management",
				"relevance": "High",
				"source_url": f"{site}/team",
				"email": f"{first}.{last}@{slug}",
				"email_source_url": f"{site}/team",
			}
		],
		"missing_information": ["Exact employee count"] if verdict == "NEEDS MORE INFORMATION" else [],
		"intelligence": {
			"company_description": f"(Simulated) {p.company_name.replace(SIM_PREFIX, '')} operates in {(p.industry or 'its sector').lower()} from {p.city or 'its home city'}.",
			"business_model": "B2B supply to regional customers (simulated).",
			"operational_analysis": "Multiple sites and growing order volume (simulated).",
			"expansion_signals": p.buying_signal or "",
		},
	}


def vp_sales(inp, settings):
	p = frappe.get_doc("HQ Prospect", inp["prospect"])
	r = _rng(p.name, "vp", inp.get("mode"))
	company = p.company_name.replace(SIM_PREFIX, "")
	sources = [e.source_url for e in p.evidence][:3]
	sender = settings.sender_company or "Savyant Systems"
	contact = (p.contact_name or "there").split(" ")[0]
	outreach = {
		"subject": f"{company}: {p.buying_signal or 'your ERP plans'}",
		"body": (
			f"Hi {contact},\n\nI noticed that {company} is {(p.buying_signal or 'growing').lower()}. "
			f"Teams at that stage often find that stock, purchasing and accounts drift apart across spreadsheets and separate tools.\n\n"
			f"{sender} implements ERPNext for {(p.industry or 'growing').lower()} businesses, bringing inventory, manufacturing and accounts into one system.\n\n"
			f"Would a short call next week be useful to compare notes on what you are planning?"
		),
		"personalization_reason": f"Refers to the public signal: {p.buying_signal}",
		"referenced_signal": p.buying_signal or "",
		"cta": "Short call next week",
		"sources_used": sources,
	}
	if inp.get("mode") == "revise_draft":
		outreach["body"] = outreach["body"].replace("Teams at that stage often find", "Businesses at that stage commonly see")
		return {"outreach": outreach, "changes_made": "Softened the opening claim and kept it tied to the public signal (simulated revision)."}
	w = {"buying_intent": 25, "icp_fit": 20, "migration_opportunity": 15, "size_growth": 10, "decision_maker": 10, "signal_strength": 10, "evidence_quality": 10}
	quality = r.uniform(0.55, 0.95)
	scores = {k: {"score": int(round(v * min(1, quality + r.uniform(-0.1, 0.1)))), "explanation": "Simulated assessment based on the recorded evidence."} for k, v in w.items()}
	return {
		"scores": scores,
		"conversion": {"probability_percent": int(quality * 40), "confidence": "Medium", "reasons": "Active project signal (simulated)", "risks": "May already have a partner (simulated)", "missing_information": "Budget and timeline"},
		"report": {k: f"(Simulated) {k.replace('_', ' ').capitalize()} for {company}." for k in ("company_overview", "business_model", "current_erp", "erp_challenges", "buying_signals", "possible_requirements", "service_fit", "decision_maker_analysis", "outreach_approach", "next_action")},
		"recommended_action": "Review and approve the first email",
		"outreach": outreach,
	}


def senior_reviewer(inp):
	d = frappe.get_doc("HQ Outreach Draft", inp["outreach_draft"])
	r = _rng(d.name, d.revision_count)
	first_round_revision = (d.revision_count or 0) == 0 and r.random() < 0.3
	scores = {"research_accuracy": 22, "personalization": 17, "business_relevance": 17, "professional_communication": 13, "value_proposition": 8, "cta_quality": 8}
	if first_round_revision:
		scores["personalization"] = 12
	return {
		"scores": scores,
		"checklist": [{"item": "Company information correct", "passed": True}, {"item": "No unsupported claims", "passed": not first_round_revision}],
		"issues": [{"severity": "major", "issue": "Opening generalises about the company's problems (simulated finding)"}] if first_round_revision else [],
		"unsupported_claims": [],
		"factual_errors": [],
		"compliance_risk": False,
		"spam_risk": "Low",
		"result": "REVISION REQUIRED" if first_round_revision else "APPROVED",
		"feedback": "Simulated review: tighten the opening." if first_round_revision else "Simulated review: clear, relevant and concise.",
		"revision_instructions": "1. Do not assume problems; tie the opening to the public signal only." if first_round_revision else "",
	}


def sales_director(inp):
	m = (inp.get("metrics") or {}).get("overview") or {}
	return {
		"headline": f"Simulation: {m.get('qualified_today', 0)} of {m.get('daily_target', 10)} qualified leads, {m.get('pending_approval', 0)} drafts waiting",
		"executive_summary": "This brief was produced in Simulation Mode with sample data; no real research or API calls were made.",
		"recommended_actions": ["Review the drafts in Outreach Drafts to see the approval flow", "Add an Anthropic API key and switch Simulation Mode off for real research"],
		"quality_findings": [],
		"rework_requests": [],
	}


# ---------------------------------------------------------------- Messages API stand-in


def create_message(client, params, use_fallback=False):
	messages = params["messages"]
	role = _role(params.get("system"))
	if len(messages) > 1 or role == "AUX":
		return {"content": [{"type": "text", "text": "Done (simulation)."}], "stop_reason": "end_turn", "usage": {"input_tokens": 0, "output_tokens": 0}, "model": "simulation"}
	if not frappe.flags.in_test:
		time.sleep(random.uniform(1.2, 2.8))  # so the live views show the agent at work
	inp = _input(messages[0]["content"])
	settings = frappe.get_cached_doc("HQ Settings")
	if role == "AGENT-1":
		data = lead_hunter(inp)
	elif role == "AGENT-2":
		data = lead_qualifier(inp)
	elif role == "AGENT-3":
		data = vp_sales(inp, settings)
	elif role == "AGENT-4":
		data = senior_reviewer(inp)
	else:
		data = sales_director(inp)
	content = [{"type": "text", "text": f"Simulation: preparing the {role} result."}]
	if role in ("AGENT-1", "AGENT-2"):
		content.append({"type": "server_tool_use", "id": "srvtoolu_sim", "name": "web_search", "input": {"query": "(simulated search)"}})
	content.append({"type": "tool_use", "id": "toolu_sim", "name": "submit_result", "input": data})
	return {"content": content, "stop_reason": "tool_use", "usage": {"input_tokens": 0, "output_tokens": 0}, "model": "simulation"}


def email_on_page(email, url):
	"""Simulation: emails on `.example` pages count as published; anything else is refused."""
	ok = (email or "").lower().endswith(".example") and (url or "").startswith("https://")
	return ok, "simulated page check" if ok else "not a simulation address"


# ---------------------------------------------------------------- cleanup


@frappe.whitelist(methods=["POST"])
def delete_simulation_data():
	from savyant_hq import permissions

	permissions.require_admin()
	pros = frappe.get_all("HQ Prospect", filters={"company_name": ["like", SIM_PREFIX.strip() + "%"]}, pluck="name")
	drafts = frappe.get_all("HQ Outreach Draft", filters={"prospect": ["in", pros]}, pluck="name") if pros else []
	runs = frappe.get_all("HQ Run", filters={"trigger": "Simulation"}, pluck="name")
	if drafts:
		for dt in ("HQ Human Approval", "HQ Review"):
			frappe.db.delete(dt, {"outreach_draft": ["in", drafts]})
		frappe.db.delete("HQ Agent Task", {"outreach_draft": ["in", drafts]})
		frappe.db.delete("HQ Outreach Draft", {"name": ["in", drafts]})
	if pros:
		for dt in ("HQ Lead Score", "HQ Contact", "HQ Company Intelligence", "HQ Reply", "HQ Agent Task"):
			frappe.db.delete(dt, {"prospect": ["in", pros]})
		frappe.db.delete("HQ Prospect Evidence", {"parent": ["in", pros]})
		frappe.db.delete("HQ Prospect", {"name": ["in", pros]})
	if runs:
		for dt in ("HQ Agent Log", "HQ Agent Task", "HQ Daily Brief"):
			frappe.db.delete(dt, {"run": ["in", runs]})
		frappe.db.delete("HQ Run", {"name": ["in", runs]})
	frappe.db.delete("HQ Agent Task", {"model": "simulation"})
	frappe.db.commit()
	return {"prospects": len(pros), "drafts": len(drafts), "runs": len(runs)}
