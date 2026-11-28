"""Tools the agents can call. Each tool is a Python function plus a JSON schema for Claude.

An agent can only call the tools listed on its HQ Agent record. Research tools only read; the only
writing tools are the auxiliary agents' draft / classification tools, and those go through DocType
controllers so the hard rules (Do Not Contact, review, human approval) cannot be skipped.
Primary agents return their work through `submit_result`, which is validated against the agent's
output schema; Python code then saves it (see agents/*.py).
"""

import json

import frappe
import jsonschema
from frappe.utils import cint, validate_email_address

from savyant_hq.ai import model_manager
from savyant_hq.research import companies_house, opencorporates, web_search, website_research
from savyant_hq.sales import duplicate_detection
from savyant_hq.utils import commit, truncate

SERVER_TOOLS = {"web_search"}
TOOLS: dict = {}
S = {"type": "string"}
I = {"type": "integer"}
DRAFT_TYPES = ["First Touch", "Follow-up 1", "Follow-up 2", "Follow-up 3", "Reply"]
REPLY_CLASSES = ["Interested", "Question", "Not Interested", "Out of Office", "Unsubscribe", "Other"]


class ToolContext:
	def __init__(self, run=None, task=None, agent=None, prospect=None, draft=None, reply=None, allowed=None, output_schema=None):
		self.run = run
		self.task = task
		self.agent = agent
		self.prospect = prospect
		self.draft = draft
		self.reply = reply
		self.allowed = set(allowed or [])
		self.output_schema = output_schema


def tool(name, description, properties, required=None):
	def deco(fn):
		TOOLS[name] = {"fn": fn, "schema": {"name": name, "description": description, "input_schema": {"type": "object", "properties": properties, "required": required or []}}}
		return fn

	return deco


def build_tool_schemas(names, settings, model, output_schema=None):
	provider = web_search.get_provider(settings)
	out = []
	for n in names:
		if n == "web_search":
			if provider.server_side:
				out.append(model_manager.web_search_tool(model, cint(settings.web_search_max_uses) or 8))
		elif n == "search_web":
			if not provider.server_side and provider.name != "Disabled":
				out.append(TOOLS[n]["schema"])
		elif n == "submit_result":
			if output_schema:
				out.append({"name": "submit_result", "description": "Submit your final result. Call exactly once, when your work is complete.", "input_schema": output_schema})
		elif n in TOOLS:
			out.append(TOOLS[n]["schema"])
	return out


def execute(ctx: ToolContext, name: str, args: dict):
	if name == "submit_result":
		if "submit_result" not in ctx.allowed or not ctx.output_schema:
			raise ValueError("submit_result is not available to this agent")
		return validate_submission(ctx.output_schema, args)
	if name not in TOOLS or name not in ctx.allowed:
		raise ValueError(f"Tool '{name}' is not available to this agent")
	props = TOOLS[name]["schema"]["input_schema"]["properties"]
	clean = {k: v for k, v in (args or {}).items() if k in props}
	return TOOLS[name]["fn"](ctx, **clean)


def validate_submission(schema, data):
	validator = jsonschema.Draft202012Validator(schema)
	errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
	if errors:
		msgs = [f"{'/'.join(str(p) for p in e.path) or '(root)'}: {e.message[:200]}" for e in errors[:10]]
		return {"accepted": False, "errors": msgs, "message": "Your result does not match the schema. Fix these errors and call submit_result again."}
	return {"accepted": True, "data": data}


# ---------------------------------------------------------------- research tools


@tool("fetch_url", "Open a public web page and return its title, readable text, emails printed on it and useful links (about/team/contact/careers/news). LinkedIn and pages disallowed by robots.txt are refused.", {"url": S}, ["url"])
def t_fetch_url(ctx, url):
	return website_research.fetch_url(url)


@tool("search_web", "Search the web with the configured search provider. Returns titles, URLs, snippets and dates.", {"query": S, "country": {"type": "string", "description": "2-letter country code, optional"}, "count": I}, ["query"])
def t_search_web(ctx, query, country=None, count=10):
	return web_search.get_provider().search(query, count, country)


@tool(
	"uk_company_search",
	"Search UK Companies House for ACTIVE companies. Use sic_codes (comma separated) and/or location for discovery, or query for a name search.",
	{"query": S, "sic_codes": S, "location": S, "incorporated_from": {"type": "string", "description": "YYYY-MM-DD"}, "limit": I},
)
def t_uk_company_search(ctx, query=None, sic_codes=None, location=None, incorporated_from=None, limit=20):
	return companies_house.ch_search(query, sic_codes, location, incorporated_from, limit)


@tool("uk_company_profile", "UK Companies House profile and active officers (directors) of one company.", {"company_number": S}, ["company_number"])
def t_uk_company_profile(ctx, company_number):
	return companies_house.ch_profile(company_number)


@tool(
	"global_company_search",
	"Search official company registries worldwide through OpenCorporates. jurisdiction_code is the lowercase ISO country code (e.g. 'in', 'de', 'nl', 'ae'); leave it empty if unsure.",
	{"query": S, "jurisdiction_code": S, "limit": I},
	["query"],
)
def t_global_company_search(ctx, query, jurisdiction_code=None, limit=10):
	return opencorporates.oc_search(query, jurisdiction_code, limit)


@tool("check_duplicate", "Check whether a company is already in the Savyant HQ pipeline (by normalised name + country, or website domain).", {"company_name": S, "country": S, "website": S}, ["company_name"])
def t_check_duplicate(ctx, company_name, country=None, website=None):
	existing = duplicate_detection.find_duplicate(company_name, country, website)
	return {"duplicate": bool(existing), "prospect": existing}


# ---------------------------------------------------------------- read tools


def _prospect(name):
	if not name or not frappe.db.exists("HQ Prospect", name):
		raise ValueError(f"Prospect '{name}' not found")
	return frappe.get_doc("HQ Prospect", name)


def prospect_dossier(p):
	intel = frappe.db.get_value(
		"HQ Company Intelligence",
		{"prospect": p.name},
		["company_description", "business_model", "operational_analysis", "erp_analysis", "expansion_signals", "research_findings"],
		as_dict=True,
	) or {}
	contacts = frappe.get_all(
		"HQ Contact",
		filters={"prospect": p.name},
		fields=["name", "contact_name", "designation", "department", "decision_maker_relevance", "public_profile_url", "source_url", "business_email", "email_verification_status"],
	)
	return {
		"prospect": p.name,
		"company_name": p.company_name,
		"website": p.website,
		"region": p.region,
		"country": p.country,
		"city": p.city,
		"industry": p.industry,
		"industry_category": p.industry_category,
		"registration_number": p.registration_number,
		"company_status": p.company_status,
		"employees": {"count": p.employee_count, "estimate": p.employee_estimate, "type": p.employee_count_type, "source": p.employee_evidence},
		"buying_signal": {"label": p.buying_signal, "category": p.buying_signal_category, "summary": p.signal_summary, "source": p.discovery_source, "published_on": str(p.source_published_on or "")},
		"current_erp": p.current_erp,
		"erp_category": p.erp_category,
		"migration_opportunity": p.migration_opportunity,
		"research_summary": p.research_summary,
		"qualification": {"status": p.qualification_status, "note": p.qualification_note},
		"score": {"lead_score": p.fit_score, "priority": p.priority},
		"business_email": p.business_email,
		"do_not_contact": bool(p.do_not_contact),
		"contacts": contacts,
		"evidence": [
			{"url": e.source_url, "domain": e.source_domain, "type": e.source_type, "verifies": e.verifies, "claim": e.claim, "published_on": str(e.published_on or "")}
			for e in p.evidence
		],
		"intelligence": intel,
	}


@tool("get_prospect", "Everything recorded about a prospect: company data, evidence, contacts, intelligence.", {"prospect": S}, ["prospect"])
def t_get_prospect(ctx, prospect):
	return prospect_dossier(_prospect(prospect))


@tool("get_draft_for_review", "The outreach draft to review, with the prospect dossier and earlier reviews.", {"outreach_draft": S}, ["outreach_draft"])
def t_get_draft(ctx, outreach_draft):
	if ctx.draft and outreach_draft != ctx.draft:
		raise ValueError(f"You may only review {ctx.draft} in this task")
	d = frappe.get_doc("HQ Outreach Draft", outreach_draft)
	reviews = frappe.get_all(
		"HQ Review",
		filters={"outreach_draft": d.name},
		fields=["revision_round", "review_result", "review_score", "feedback", "revision_instructions"],
		order_by="creation asc",
	)
	return {
		"draft": {
			"name": d.name,
			"type": d.draft_type,
			"channel": d.channel,
			"to_email": d.to_email,
			"subject": d.subject,
			"body": d.body,
			"personalization_reason": d.personalization_reason,
			"buying_signal_ref": d.buying_signal_ref,
			"cta": d.recommended_cta,
			"sources_used": d.sources_used,
			"revision_count": d.revision_count,
			"human_feedback": d.human_feedback,
		},
		"previous_reviews": reviews,
		"prospect": prospect_dossier(_prospect(d.prospect)),
	}


@tool("get_outreach_history", "All drafts, sent messages and replies for a prospect, oldest first.", {"prospect": S}, ["prospect"])
def t_get_history(ctx, prospect):
	_prospect(prospect)
	drafts = frappe.get_all("HQ Outreach Draft", filters={"prospect": prospect}, fields=["name", "channel", "draft_type", "status", "subject", "body", "sent_on", "creation"], order_by="creation asc")
	replies = frappe.get_all("HQ Reply", filters={"prospect": prospect}, fields=["name", "received_on", "classification", "subject", "content", "summary"], order_by="creation asc")
	for d in drafts:
		d["body"] = truncate(d["body"], 3000)
	for r in replies:
		r["content"] = truncate(r["content"], 4000)
	return {"drafts": drafts, "replies": replies}


# ---------------------------------------------------------------- auxiliary write tools


@tool(
	"create_outreach_draft",
	"Save a follow-up or reply draft. It goes to Agent 4 review and then human approval. Nothing is sent by this tool.",
	{"prospect": S, "channel": {"type": "string", "enum": ["Email", "LinkedIn"]}, "draft_type": {"type": "string", "enum": DRAFT_TYPES}, "subject": S, "body": S, "to_email": S},
	["prospect", "channel", "draft_type", "body"],
)
def t_create_draft(ctx, prospect, channel, draft_type, body, subject=None, to_email=None):
	from savyant_hq.sales import outreach_generator

	p = _prospect(prospect)
	if channel == "Email" and to_email and not validate_email_address(to_email):
		return {"status": "refused", "message": "to_email is not a valid email"}
	try:
		draft = outreach_generator.create_draft(
			p,
			{"subject": subject or "", "body": body, "personalization_reason": "", "referenced_signal": "", "cta": "", "sources_used": []},
			agent=ctx.agent,
			draft_type=draft_type,
			channel=channel,
			to_email=to_email,
			reply=ctx.reply,
		)
	except outreach_generator.DraftRefused as e:
		return {"status": "refused", "message": str(e)}
	return {"status": "sent_to_review", "draft": draft}


@tool(
	"classify_reply",
	"Save the classification of an inbound reply.",
	{"reply": S, "classification": {"type": "string", "enum": REPLY_CLASSES}, "summary": S, "suggested_action": S},
	["reply", "classification", "summary"],
)
def t_classify_reply(ctx, reply, classification, summary, suggested_action=None):
	from savyant_hq.sales import outreach_generator

	if classification not in REPLY_CLASSES:
		raise ValueError(f"classification must be one of {REPLY_CLASSES}")
	r = frappe.get_doc("HQ Reply", reply)
	r.classification = classification
	r.summary = (summary or "")[:2000]
	r.suggested_action = (suggested_action or "")[:2000]
	r.save(ignore_permissions=True)
	p = frappe.get_doc("HQ Prospect", r.prospect)
	if classification == "Interested":
		p.status = "Interested"
	elif classification == "Question":
		p.status = "Replied"
	elif classification in ("Not Interested", "Unsubscribe"):
		p.status = "Not Interested"
		if classification == "Unsubscribe":
			p.do_not_contact = 1
		outreach_generator.reject_open_drafts(p.name, f"Prospect replied: {classification}")
	p.save(ignore_permissions=True)
	commit()
	return {"status": "saved", "prospect_status": p.status}


def tool_names():
	return sorted(list(TOOLS) + list(SERVER_TOOLS) + ["submit_result"])


def dumps(obj):
	return json.dumps(obj, default=str, ensure_ascii=False)
