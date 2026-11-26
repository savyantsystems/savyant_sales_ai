"""Tools the agents can call. Each tool is a plain Python function plus a JSON schema for Claude.

Agents only get the tools listed on their HQ Agent record. Every write goes through the
DocType controllers, so the hard rules (2-source verification, approval) cannot be skipped.
"""

import json

import frappe
from frappe.utils import add_to_date, cint, flt, now_datetime, today, validate_email_address

from savyant_hq.engine import sources
from savyant_hq.engine.utils import dedupe_key, domain_of, root_domain, truncate

REGIONS = ["India", "UK", "Europe", "UAE"]
SOURCE_TYPES = ["Registry", "Company Website", "News", "Job Posting", "Directory", "Social", "Other"]
DRAFT_TYPES = ["First Touch", "Follow-up 1", "Follow-up 2", "Follow-up 3", "Reply"]
REPLY_CLASSES = ["Interested", "Question", "Not Interested", "Out of Office", "Unsubscribe", "Other"]

# Server-side tools run by Anthropic, not by us.
SERVER_TOOLS = {"web_search"}

TOOLS: dict = {}


class ToolContext:
	def __init__(self, run=None, task=None, agent=None, prospect=None, reply=None, allowed=None, max_create=None):
		self.run = run
		self.task = task
		self.agent = agent
		self.prospect = prospect
		self.reply = reply
		self.allowed = set(allowed or [])
		self.max_create = max_create
		self.created = 0


def tool(name, description, properties, required=None):
	def deco(fn):
		TOOLS[name] = {
			"fn": fn,
			"schema": {
				"name": name,
				"description": description,
				"input_schema": {"type": "object", "properties": properties, "required": required or []},
			},
		}
		return fn

	return deco


def build_tool_schemas(names, settings):
	out = []
	for n in names:
		if n == "web_search":
			if cint(settings.enable_web_search):
				out.append({"type": "web_search_20250305", "name": "web_search", "max_uses": cint(settings.web_search_max_uses) or 5})
		elif n in TOOLS:
			out.append(TOOLS[n]["schema"])
	return out


def execute(ctx: ToolContext, name: str, args: dict):
	if name not in TOOLS or name not in ctx.allowed:
		raise ValueError(f"Tool '{name}' is not available to this agent")
	props = TOOLS[name]["schema"]["input_schema"]["properties"]
	clean = {k: v for k, v in (args or {}).items() if k in props}
	return TOOLS[name]["fn"](ctx, **clean)


# ------------------------------------------------------------------ helpers

S = {"type": "string"}
I = {"type": "integer"}
B = {"type": "boolean"}


def _prospect(name):
	if not name or not frappe.db.exists("HQ Prospect", name):
		raise ValueError(f"Prospect '{name}' not found")
	return frappe.get_doc("HQ Prospect", name)


def _evidence_row(source_url, source_type, claim, agent):
	if not source_url or not domain_of(source_url):
		raise ValueError("source_url must be a full URL")
	return {
		"source_url": source_url[:500],
		"source_type": source_type if source_type in SOURCE_TYPES else "Other",
		"claim": (claim or "")[:1000],
		"found_by": agent,
		"found_on": now_datetime(),
	}


def prospect_summary(p):
	return {
		"prospect": p.name,
		"company_name": p.company_name,
		"region": p.region,
		"country": p.country,
		"city": p.city,
		"website": p.website,
		"industry": p.industry,
		"registration_number": p.registration_number,
		"employee_estimate": p.employee_estimate,
		"status": p.status,
		"verified": bool(p.verified),
		"fit_score": p.fit_score,
		"buying_signal": p.buying_signal,
		"signal_summary": p.signal_summary,
		"verification_note": p.verification_note,
		"contact": {
			"name": p.contact_name,
			"role": p.contact_role,
			"email": p.contact_email,
			"linkedin": p.contact_linkedin,
			"source": p.contact_source,
		},
		"do_not_contact": bool(p.do_not_contact),
		"evidence": [
			{"url": e.source_url, "domain": e.source_domain, "type": e.source_type, "claim": e.claim, "found_by": e.found_by}
			for e in p.evidence
		],
		"distinct_evidence_domains": p.distinct_evidence_domains(),
	}


# ------------------------------------------------------------------ research tools


@tool("fetch_url", "Download a public web page and return its title, readable text, emails shown on the page and useful links (about/team/contact/careers/news).", {"url": S}, ["url"])
def t_fetch_url(ctx, url):
	return sources.fetch_url(url)


@tool(
	"uk_company_search",
	"Search UK Companies House for ACTIVE companies. Use sic_codes (comma separated) and/or location for discovery, or query for a name search.",
	{"query": S, "sic_codes": S, "location": S, "incorporated_from": {"type": "string", "description": "YYYY-MM-DD"}, "limit": I},
)
def t_uk_company_search(ctx, query=None, sic_codes=None, location=None, incorporated_from=None, limit=20):
	return sources.ch_search(query, sic_codes, location, incorporated_from, limit)


@tool("uk_company_profile", "Get a UK company's Companies House profile and active officers (directors).", {"company_number": S}, ["company_number"])
def t_uk_company_profile(ctx, company_number):
	return sources.ch_profile(company_number)


@tool(
	"global_company_search",
	"Search official company registries worldwide through OpenCorporates. jurisdiction_code is the lowercase ISO country code (e.g. 'in', 'de', 'nl', 'fr', 'ie'); leave it empty if unsure.",
	{"query": S, "jurisdiction_code": S, "limit": I},
	["query"],
)
def t_global_company_search(ctx, query, jurisdiction_code=None, limit=10):
	return sources.oc_search(query, jurisdiction_code, limit)


# ------------------------------------------------------------------ prospect tools


@tool("list_existing_prospects", "List companies already in our pipeline so you do not add duplicates.", {"region": {"type": "string", "enum": REGIONS}, "limit": I})
def t_list_existing(ctx, region=None, limit=300):
	filters = {"region": region} if region else {}
	rows = frappe.get_all("HQ Prospect", filters=filters, fields=["company_name", "country", "website_domain"], limit=min(cint(limit) or 300, 1000), order_by="creation desc")
	return [f"{r.company_name} ({r.country or '-'}) {r.website_domain or ''}".strip() for r in rows]


@tool(
	"create_prospect",
	"Add a NEW company to the pipeline with the source that proves it exists and fits. Returns status 'created' or 'duplicate'.",
	{
		"company_name": S,
		"region": {"type": "string", "enum": REGIONS},
		"country": S,
		"city": S,
		"website": S,
		"industry": S,
		"registration_number": S,
		"source_url": S,
		"source_type": {"type": "string", "enum": SOURCE_TYPES},
		"claim": {"type": "string", "description": "What the source shows, in one or two sentences"},
	},
	["company_name", "region", "country", "source_url", "source_type", "claim"],
)
def t_create_prospect(ctx, company_name, region, country, source_url, source_type, claim, city=None, website=None, industry=None, registration_number=None):
	if ctx.max_create is not None and ctx.created >= ctx.max_create:
		return {"status": "limit_reached", "message": f"You may create at most {ctx.max_create} prospects in this task. Stop now."}
	if region not in REGIONS:
		raise ValueError(f"region must be one of {REGIONS}")
	existing = frappe.db.get_value("HQ Prospect", {"dedupe_key": dedupe_key(company_name, country)}, "name")
	if not existing and website:
		existing = frappe.db.get_value("HQ Prospect", {"website_domain": root_domain(domain_of(website))}, "name")
	if existing:
		return {"status": "duplicate", "prospect": existing}

	doc = frappe.get_doc(
		{
			"doctype": "HQ Prospect",
			"company_name": company_name.strip()[:140],
			"region": region,
			"country": country,
			"city": city,
			"website": website,
			"industry": industry,
			"registration_number": registration_number,
			"status": "New",
			"source_agent": ctx.agent,
			"found_in_run": ctx.run,
			"evidence": [_evidence_row(source_url, source_type, claim, ctx.agent)],
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	ctx.created += 1
	return {"status": "created", "prospect": doc.name}


@tool("get_prospect", "Get everything we know about a prospect, including all evidence.", {"prospect": S}, ["prospect"])
def t_get_prospect(ctx, prospect):
	return prospect_summary(_prospect(prospect))


@tool(
	"add_evidence",
	"Record a source that supports a fact about the prospect. One call per source.",
	{"prospect": S, "source_url": S, "source_type": {"type": "string", "enum": SOURCE_TYPES}, "claim": S},
	["prospect", "source_url", "source_type", "claim"],
)
def t_add_evidence(ctx, prospect, source_url, source_type, claim):
	p = _prospect(prospect)
	for e in p.evidence:
		if e.source_url == source_url and (e.claim or "") == (claim or ""):
			return {"status": "already_recorded"}
	p.append("evidence", _evidence_row(source_url, source_type, claim, ctx.agent))
	p.save(ignore_permissions=True)
	frappe.db.commit()
	return {"status": "added", "distinct_evidence_domains": p.distinct_evidence_domains()}


@tool(
	"update_prospect",
	"Update research fields on a prospect. buying_signal is a short label (max 8 words); signal_summary is 2-4 factual sentences.",
	{
		"prospect": S,
		"website": S,
		"industry": S,
		"city": S,
		"employee_estimate": S,
		"registration_number": S,
		"buying_signal": S,
		"signal_summary": S,
		"notes": S,
	},
	["prospect"],
)
def t_update_prospect(ctx, prospect, **fields):
	p = _prospect(prospect)
	changed = {k: v for k, v in fields.items() if v not in (None, "")}
	if "buying_signal" in changed:
		changed["buying_signal"] = str(changed["buying_signal"])[:140]
	p.update(changed)
	p.save(ignore_permissions=True)
	frappe.db.commit()
	return {"status": "updated", "fields": list(changed)}


@tool(
	"set_verification",
	"Final verification decision. verified=true needs evidence from at least 2 different domains, otherwise it is refused.",
	{"prospect": S, "verified": B, "note": {"type": "string", "description": "Why, citing which sources confirm what"}},
	["prospect", "verified", "note"],
)
def t_set_verification(ctx, prospect, verified, note):
	p = _prospect(prospect)
	if verified:
		domains = p.distinct_evidence_domains()
		if len(domains) < 2:
			return {"status": "refused", "message": f"Need evidence from at least 2 independent domains; currently: {domains}. Add evidence or reject."}
		p.verified = 1
		p.status = "Verified"
	else:
		p.verified = 0
		p.status = "Rejected"
	p.verification_note = (note or "")[:2000]
	p.save(ignore_permissions=True)
	frappe.db.commit()
	return {"status": p.status}


@tool(
	"set_score",
	"Save the ICP fit score (0-100) and the reason.",
	{"prospect": S, "fit_score": I, "reason": S},
	["prospect", "fit_score", "reason"],
)
def t_set_score(ctx, prospect, fit_score, reason):
	p = _prospect(prospect)
	min_score = cint(frappe.db.get_single_value("HQ Settings", "min_fit_score")) or 60
	p.fit_score = max(0, min(100, cint(fit_score)))
	p.score_reason = (reason or "")[:2000]
	p.scored = 1
	if p.fit_score < min_score and p.status == "Verified":
		p.status = "Unqualified"
	p.save(ignore_permissions=True)
	frappe.db.commit()
	return {"status": p.status, "fit_score": p.fit_score}


@tool(
	"set_contact",
	"Save the decision maker. contact_email is accepted ONLY if it appears on the source_url page (no guessed emails).",
	{"prospect": S, "contact_name": S, "contact_role": S, "source_url": S, "contact_email": S, "contact_linkedin": S},
	["prospect", "contact_name", "contact_role", "source_url"],
)
def t_set_contact(ctx, prospect, contact_name, contact_role, source_url, contact_email=None, contact_linkedin=None):
	p = _prospect(prospect)
	result = {"status": "saved"}
	email = (contact_email or "").strip()
	if email:
		if not validate_email_address(email):
			result["email"] = "rejected: not a valid email"
			email = ""
		else:
			try:
				page = sources.fetch_url(source_url, max_chars=200000)
				on_page = {e.lower() for e in page.get("emails_on_page", [])}
				if email.lower() not in on_page and email.lower() not in (page.get("text") or "").lower():
					result["email"] = "rejected: email not found on source_url (never guess emails)"
					email = ""
			except Exception as e:
				result["email"] = f"rejected: could not open source_url to confirm ({e})"
				email = ""
	p.contact_name = (contact_name or "")[:140]
	p.contact_role = (contact_role or "")[:140]
	p.contact_source = source_url[:500]
	if email:
		p.contact_email = email
	if contact_linkedin and "linkedin.com" in contact_linkedin:
		p.contact_linkedin = contact_linkedin[:500]
	p.append("evidence", _evidence_row(source_url, "Company Website" if root_domain(domain_of(source_url)) == p.website_domain else "Other", f"Contact: {contact_name}, {contact_role}", ctx.agent))
	p.save(ignore_permissions=True)
	frappe.db.commit()
	return result


# ------------------------------------------------------------------ outreach tools


@tool(
	"get_outreach_history",
	"All drafts, sent messages and replies for a prospect, oldest first.",
	{"prospect": S},
	["prospect"],
)
def t_get_history(ctx, prospect):
	_prospect(prospect)
	drafts = frappe.get_all(
		"HQ Outreach Draft",
		filters={"prospect": prospect},
		fields=["name", "channel", "draft_type", "status", "subject", "body", "sent_on", "creation"],
		order_by="creation asc",
	)
	replies = frappe.get_all(
		"HQ Reply",
		filters={"prospect": prospect},
		fields=["name", "received_on", "classification", "subject", "content", "summary"],
		order_by="creation asc",
	)
	for d in drafts:
		d["body"] = truncate(d["body"], 3000)
	for r in replies:
		r["content"] = truncate(r["content"], 4000)
	return {"drafts": drafts, "replies": replies}


@tool(
	"create_outreach_draft",
	"Save a message for HUMAN APPROVAL. Nothing is sent by this tool. Body is plain text.",
	{
		"prospect": S,
		"channel": {"type": "string", "enum": ["Email", "LinkedIn"]},
		"draft_type": {"type": "string", "enum": DRAFT_TYPES},
		"subject": S,
		"body": S,
		"to_email": S,
	},
	["prospect", "channel", "draft_type", "body"],
)
def t_create_draft(ctx, prospect, channel, draft_type, body, subject=None, to_email=None):
	p = _prospect(prospect)
	if p.do_not_contact:
		return {"status": "refused", "message": "Prospect is Do Not Contact"}
	if draft_type not in DRAFT_TYPES:
		raise ValueError(f"draft_type must be one of {DRAFT_TYPES}")
	to = None
	if channel == "Email":
		to = (to_email or p.contact_email or "").strip()
		if not to or not validate_email_address(to):
			return {"status": "refused", "message": "No valid email for this prospect; use LinkedIn or stop"}
		if not subject:
			return {"status": "refused", "message": "Email drafts need a subject"}
	elif channel == "LinkedIn" and len(body) > 1900:
		return {"status": "refused", "message": "LinkedIn messages must be under 1900 characters"}

	if frappe.db.exists("HQ Outreach Draft", {"prospect": p.name, "draft_type": draft_type, "status": ["in", ["Draft", "Pending Approval", "Approved"]]}):
		return {"status": "refused", "message": f"A {draft_type} draft is already waiting for this prospect"}

	doc = frappe.get_doc(
		{
			"doctype": "HQ Outreach Draft",
			"prospect": p.name,
			"channel": channel,
			"draft_type": draft_type,
			"subject": (subject or "")[:140],
			"body": body,
			"to_email": to,
			"status": "Pending Approval",
			"sequence_no": frappe.db.count("HQ Outreach Draft", {"prospect": p.name}) + 1,
			"reply": ctx.reply,
			"created_by_agent": ctx.agent,
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return {"status": "pending_approval", "draft": doc.name}


@tool(
	"classify_reply",
	"Save the classification of an inbound reply.",
	{"reply": S, "classification": {"type": "string", "enum": REPLY_CLASSES}, "summary": S, "suggested_action": S},
	["reply", "classification", "summary"],
)
def t_classify_reply(ctx, reply, classification, summary, suggested_action=None):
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
		for name in frappe.get_all("HQ Outreach Draft", filters={"prospect": p.name, "status": ["in", ["Draft", "Pending Approval"]]}, pluck="name"):
			d = frappe.get_doc("HQ Outreach Draft", name)
			d.flags.status_change_allowed = True
			d.status = "Rejected"
			d.reject_reason = f"Prospect replied: {classification}"
			d.save(ignore_permissions=True)
	p.save(ignore_permissions=True)
	frappe.db.commit()
	return {"status": "saved", "prospect_status": p.status}


# ------------------------------------------------------------------ reporting tools


def pipeline_stats(hours=24):
	since = add_to_date(now_datetime(), hours=-int(hours or 24))
	count = frappe.db.count

	def by(field, doctype, after=None):
		# field / doctype are internal constants, never user input
		cond, vals = ("where creation >= %s", (after,)) if after else ("", ())
		rows = frappe.db.sql(f"select `{field}`, count(*) from `tab{doctype}` {cond} group by `{field}`", vals)
		return {r[0] or "-": r[1] for r in rows}

	new_verified = frappe.get_all(
		"HQ Prospect",
		filters={"verified": 1, "modified": [">=", since]},
		fields=["name", "company_name", "region", "buying_signal", "fit_score", "status"],
		order_by="fit_score desc",
		limit=10,
	)
	pending = frappe.get_all(
		"HQ Outreach Draft",
		filters={"status": "Pending Approval"},
		fields=["name", "prospect", "draft_type", "channel", "subject"],
		order_by="creation asc",
		limit=25,
	)
	for d in pending:
		d["company"] = frappe.db.get_value("HQ Prospect", d["prospect"], "company_name")
	replies = frappe.get_all(
		"HQ Reply",
		filters={"creation": [">=", since]},
		fields=["name", "prospect", "classification", "summary"],
		limit=25,
	)
	for r in replies:
		r["company"] = frappe.db.get_value("HQ Prospect", r["prospect"], "company_name")
	failed = frappe.get_all("HQ Agent Task", filters={"status": "Failed", "creation": [">=", since]}, fields=["name", "agent"], limit=20)
	spent = flt(frappe.db.sql("select coalesce(sum(est_cost), 0) from `tabHQ Agent Task` where creation >= %s", (today(),))[0][0], 4)
	return {
		"period_hours": hours,
		"companies_found": count("HQ Prospect", {"creation": [">=", since]}),
		"found_by_region": by("region", "HQ Prospect", since),
		"verified_total": count("HQ Prospect", {"verified": 1}),
		"verified_in_period": len(new_verified),
		"rejected_in_period": count("HQ Prospect", {"status": "Rejected", "modified": [">=", since]}),
		"pipeline_by_status": by("status", "HQ Prospect"),
		"top_new_verified": new_verified,
		"drafts_pending_approval": count("HQ Outreach Draft", {"status": "Pending Approval"}),
		"pending_drafts": pending,
		"emails_sent_in_period": count("HQ Outreach Draft", {"status": "Sent", "sent_on": [">=", since]}),
		"replies_in_period": replies,
		"failed_tasks": failed,
		"spent_today_usd": spent,
		"dry_run": bool(cint(frappe.db.get_single_value("HQ Settings", "dry_run"))),
	}


@tool("get_pipeline_stats", "Numbers and lists for the morning brief (last N hours, default 24).", {"hours": I})
def t_stats(ctx, hours=24):
	return pipeline_stats(hours)


@tool(
	"save_daily_brief",
	"Save the morning brief. content_html uses only simple tags: h3, h4, p, ul, li, b, table, tr, th, td.",
	{"headline": S, "content_html": S},
	["headline", "content_html"],
)
def t_save_brief(ctx, headline, content_html):
	doc = frappe.get_doc(
		{
			"doctype": "HQ Daily Brief",
			"brief_date": today(),
			"run": ctx.run,
			"headline": (headline or "Morning brief")[:140],
			"content": content_html,
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
	return {"status": "saved", "brief": doc.name}


def tool_names():
	return sorted(list(TOOLS) + list(SERVER_TOOLS))


def dumps(obj):
	return json.dumps(obj, default=str, ensure_ascii=False)
