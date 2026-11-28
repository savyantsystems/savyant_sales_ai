"""Whitelisted endpoints for the Savyant HQ screens. Every endpoint checks roles on the server.

No endpoint returns API keys or other secrets.
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, get_fullname, now_datetime, today

from savyant_hq import permissions
from savyant_hq.monitoring import analytics
from savyant_hq.orchestration import orchestrator

# Office hours for the 3D office (site time zone). Outside these, idle agents go to the lounge.
OFFICE_DAYS = range(0, 5)  # Mon..Fri
OFFICE_START, OFFICE_END = 9, 18


# ------------------------------------------------------------------ runs


@frappe.whitelist(methods=["POST"])
def run_now(regions=None, limit=None):
	"""Start a run now. Optional: a subset of regions and a per-stage limit (test batch)."""
	permissions.require_admin()
	simulation = bool(cint(frappe.db.get_single_value("HQ Settings", "simulation_mode")))
	if not simulation and not orchestrator.api_key_set():
		frappe.throw(_("Add the API key for the selected AI provider in HQ Settings › AI Provider (or turn on Simulation Mode) before starting a run."), title=_("API key missing"))
	regions = frappe.parse_json(regions) if isinstance(regions, str) and regions.startswith("[") else ([regions] if regions else None)
	trigger = "Simulation" if simulation else ("Test" if (regions or cint(limit)) else "Manual")
	return orchestrator.start_run(trigger, regions=regions, limit=cint(limit) or None)


@frappe.whitelist()
def get_run_logs(run):
	permissions.require_reader()
	logs = frappe.get_all(
		"HQ Agent Log",
		filters={"run": run},
		fields=["name", "agent", "step_type", "tool_name", "content", "creation"],
		order_by="creation asc, name asc",
		limit=4000,
	)
	for log in logs:
		log["content"] = (log.get("content") or "")[:240]
	return logs


# ------------------------------------------------------------------ agent map / office


def _agent_status(a, last, counts, waiting, review_flags):
	if last and last.status == "Running":
		return "Running"
	if review_flags.get(a.role_key):
		return "Requires Review"
	if waiting.get(a.role_key):
		return "Waiting"
	if last and last.status == "Blocked":
		return "Setup needed"
	if last and last.status == "Failed":
		return "Failed"
	if counts.get("Completed"):
		return "Completed"
	return "Idle"


@frappe.whitelist()
def get_map_data():
	permissions.require_reader()
	agents = frappe.get_all(
		"HQ Agent",
		filters={"agent_class": ["!=", "Retired"]},
		fields=["name", "agent_name", "agent_code", "agent_role", "agent_class", "role_key", "agent_type", "enabled", "sequence", "tools", "description", "model_tier"],
		order_by="sequence asc",
	)
	counts = {}
	for agent, status, n in frappe.db.sql("select agent, status, count(*) from `tabHQ Agent Task` where creation >= %s group by agent, status", (today(),)):
		counts.setdefault(agent, {})[status] = n
	tokens = dict(frappe.db.sql("select agent, coalesce(sum(tokens_in+tokens_out),0) from `tabHQ Agent Task` where creation >= %s group by agent", (today(),)))
	waiting = {
		"lead_qualifier": frappe.db.count("HQ Prospect", {"qualification_status": "Pending"}),
		"vp_sales": frappe.db.count("HQ Prospect", {"qualification_status": "Qualified", "scored": 0, "do_not_contact": 0}),
		"senior_reviewer": frappe.db.count("HQ Outreach Draft", {"status": "Draft", "agent4_status": "Pending Review"}),
	}
	review_flags = {
		"senior_reviewer": frappe.db.count("HQ Outreach Draft", {"status": "Pending Approval", "agent4_status": "Manual Review"}),
		"vp_sales": frappe.db.count("HQ Outreach Draft", {"status": "Draft", "agent4_status": "Revision Required"}),
	}
	all_tools = set()
	for a in agents:
		a["tool_list"] = [t.strip() for t in (a.tools or "").replace("\n", ",").split(",") if t.strip()]
		all_tools.update(a["tool_list"])
		a["today"] = counts.get(a.name, {})
		a["tokens_today"] = int(tokens.get(a.name) or 0)
		last = frappe.db.get_value("HQ Agent Task", {"agent": a.name}, ["name", "status", "task_type", "prospect", "outreach_draft", "modified", "error"], as_dict=True, order_by="modified desc")
		a["status"] = _agent_status(a, last, a["today"], waiting, review_flags)
		a["waiting_items"] = waiting.get(a.role_key, 0)
		a["last_execution"] = str(last.modified) if last else None
		a["last_model"] = frappe.db.get_value("HQ Agent Task", {"agent": a.name, "status": ["!=", "Queued"]}, "model", order_by="creation desc")
		a["current_task"] = (f"{last.task_type} · {last.prospect or last.outreach_draft or ''}".strip(" ·") if last and last.status == "Running" else None)
		a["last_error"] = (last.error or "")[-300:] if last and last.status in ("Failed", "Blocked") else None
	runs = frappe.get_all(
		"HQ Run",
		fields=["name", "status", "trigger", "started_on", "ended_on", "est_cost", "tasks_completed", "tasks_failed", "total_qualified"],
		order_by="creation desc",
		limit=15,
	)
	active = next((r.name for r in runs if r.status in ("Queued", "Running")), None)
	return {"agents": agents, "tools": sorted(all_tools), "stats": analytics.overview("today"), "runs": runs, "active_run": active, "engine": ai_engine()}


@frappe.whitelist()
def get_office_data():
	"""Everything the 3D office needs: agents with their current state, wall-screen numbers, runs."""
	data = get_map_data()
	last_task = {}
	for t in frappe.get_all(
		"HQ Agent Task",
		filters={"creation": [">=", today()]},
		fields=["name", "agent", "status", "prospect", "modified"],
		order_by="modified desc",
		limit=500,
	):
		last_task.setdefault(t.agent, t)
	names = {t.prospect for t in last_task.values() if t.prospect}
	companies = dict(frappe.get_all("HQ Prospect", filters={"name": ["in", list(names)]}, fields=["name", "company_name"], as_list=True)) if names else {}
	for t in last_task.values():
		t["company"] = companies.get(t.prospect)

	pending = dict(
		frappe.db.sql(
			"""select created_by_agent, count(*) from `tabHQ Outreach Draft`
			where status = 'Pending Approval' and ifnull(created_by_agent, '') != '' group by created_by_agent"""
		)
	)
	last_log = {}
	for log in frappe.get_all(
		"HQ Agent Log",
		filters={"creation": [">=", add_to_date(now_datetime(), hours=-3)], "agent": ["is", "set"]},
		fields=["agent", "step_type", "tool_name", "content", "creation"],
		order_by="creation desc",
		limit=400,
	):
		if log.agent not in last_log:
			log["content"] = (log.content or "")[:160]
			last_log[log.agent] = log

	s = data["stats"]
	data["stats"] = {
		**s,
		"drafts_pending_approval": s["pending_approval"],
		"replies_in_period": [],
		"emails_sent_in_period": s["funnel"]["Manually Sent"],
		"verified_in_period": s["hot"],
		"companies_found": s["funnel"]["Discovered"],
		"spent_today_usd": s["spent_today"],
	}
	now = now_datetime()
	data.update(
		{
			"last_task": last_task,
			"pending_by_agent": pending,
			"last_log": last_log,
			"office_hours": now.weekday() in OFFICE_DAYS and OFFICE_START <= now.hour < OFFICE_END,
			"office_hours_label": f"Mon to Fri, {OFFICE_START}:00 to {OFFICE_END}:00",
			"user_name": get_fullname(frappe.session.user),
		}
	)
	return data


# ------------------------------------------------------------------ overview dashboard & live activity


@frappe.whitelist()
def get_overview(period="today"):
	permissions.require_reader()
	if period not in ("today", "7d", "30d", "month", "all"):
		period = "today"
	perf = frappe.get_all(
		"HQ Agent Performance",
		filters={"reporting_date": [">=", add_days(today(), -13)]},
		fields=["agent", "reporting_date", "total_tasks", "successful_tasks", "failed_tasks", "success_rate", "api_cost", "token_consumption", "quality_score", "avg_execution_time"],
		order_by="reporting_date asc",
	)
	spend = frappe.db.sql(
		"""select date(creation) d, coalesce(sum(est_cost),0) c from `tabHQ Agent Task`
		where creation >= %s group by date(creation) order by d""",
		(add_days(today(), -13),),
		as_dict=True,
	)
	return {
		"engine": ai_engine(),
		"overview": analytics.overview(period),
		"distribution": analytics.distribution(period),
		"performance": perf,
		"spend_by_day": spend,
		"agents": frappe.get_all("HQ Agent", filters={"agent_class": "Primary"}, fields=["name", "agent_code", "agent_role", "enabled"], order_by="sequence asc"),
	}


@frappe.whitelist()
def get_live_events(limit=80, after=None):
	permissions.require_reader()
	filters = {"step_type": ["in", ["Milestone", "Error", "Budget"]]}
	if after:
		filters["name"] = [">", cint(after)]
	return frappe.get_all(
		"HQ Agent Log",
		filters=filters,
		fields=["name", "run", "agent", "step_type", "content", "creation"],
		order_by="name desc",
		limit=min(cint(limit) or 80, 300),
	)


# ------------------------------------------------------------------ outreach review workspace


@frappe.whitelist()
def get_outreach_queue(status="Pending Approval", search=None):
	permissions.require_reader()
	filters = {}
	if status and status != "All":
		filters["status"] = status
	rows = frappe.get_all(
		"HQ Outreach Draft",
		filters=filters,
		fields=["name", "prospect", "draft_type", "channel", "subject", "status", "agent4_status", "review_score", "revision_count", "to_email", "modified"],
		order_by="modified desc",
		limit=200,
	)
	ids = list({r.prospect for r in rows})
	info = {p.name: p for p in frappe.get_all("HQ Prospect", filters={"name": ["in", ids]}, fields=["name", "company_name", "fit_score", "priority", "region"])} if ids else {}
	out = []
	for r in rows:
		p = info.get(r.prospect) or {}
		r.update({"company": p.get("company_name"), "lead_score": p.get("fit_score"), "priority": p.get("priority"), "region": p.get("region")})
		if search and search.lower() not in f"{r.company} {r.subject}".lower():
			continue
		out.append(r)
	return out


@frappe.whitelist()
def get_draft(name):
	permissions.require_reader()
	d = frappe.get_doc("HQ Outreach Draft", name)
	p = frappe.get_doc("HQ Prospect", d.prospect)
	review = frappe.get_all(
		"HQ Review",
		filters={"outreach_draft": name},
		fields=["name", "review_result", "review_score", "feedback", "revision_instructions", "unsupported_claims", "issues", "revision_round", "creation"],
		order_by="creation desc",
	)
	contact = frappe.db.get_value("HQ Contact", d.contact, ["contact_name", "designation", "business_email", "email_verification_status", "email_source_url"], as_dict=True) if d.contact else None
	return {
		"draft": d.as_dict(),
		"prospect": {k: p.get(k) for k in ("name", "company_name", "website", "region", "country", "industry", "buying_signal", "buying_signal_category", "fit_score", "priority", "conversion_probability", "current_erp", "erp_category", "do_not_contact", "research_summary")},
		"contact": contact,
		"reviews": review,
		"can_approve": permissions.can_approve(),
		"can_edit": permissions.can_edit_drafts(),
		"dry_run": bool(cint(frappe.db.get_single_value("HQ Settings", "dry_run"))),
	}


@frappe.whitelist(methods=["POST"])
def save_draft(name, subject=None, body=None, to_email=None):
	permissions.require_editor()
	d = frappe.get_doc("HQ Outreach Draft", name)
	if d.status not in ("Draft", "Pending Approval"):
		frappe.throw(_("This draft can no longer be edited"))
	if subject is not None:
		d.subject = subject
	if body is not None:
		d.body = body
	if to_email is not None:
		d.to_email = to_email or None
	d.save(ignore_permissions=True)
	return d.modified


@frappe.whitelist(methods=["POST"])
def draft_action(name, action, reason=None):
	"""approve | reject | request_revision | send_email | mark_sent. Role checks live in the methods."""
	d = frappe.get_doc("HQ Outreach Draft", name)
	if action == "approve":
		return d.approve(comment=reason)
	if action == "reject":
		return d.reject(reason=reason)
	if action == "request_revision":
		return d.request_revision(feedback=reason)
	if action == "send_email":
		return d.send_email()
	if action == "mark_sent":
		return d.mark_sent()
	frappe.throw(_("Unknown action"))


@frappe.whitelist(methods=["POST"])
def test_ai_connection():
	"""Checks the key and lists usable models. Listing models is free; no tokens are used."""
	permissions.require_admin()
	from savyant_hq.ai import anthropic_client, gemini_client

	s = frappe.get_single("HQ Settings")
	if s.get("ai_provider") == "Google Gemini":
		models = gemini_client.list_models(s)
		wanted = list(dict.fromkeys(m for m in [s.get("gemini_advanced_model"), s.get("gemini_model"), s.get("gemini_fast_model")] if m))
		checks = []
		for m in wanted:
			ok, err = gemini_client.ping(s, m)
			checks.append({"model": m, "available": ok, "error": err})
		return {"provider": "Google Gemini", "configured": checks, "available": sorted(models)[:80]}
	else:
		client = anthropic_client.get_client(s)
		models = [m.id for m in client.models.list(limit=100)]
		wanted = [s.advanced_model, s.default_model, s.fast_model]
	return {
		"provider": s.get("ai_provider") or "Anthropic Claude",
		"configured": [{"model": m, "available": m in models} for m in wanted if m],
		"available": sorted(models)[:80],
	}


def ai_engine(s=None) -> dict:
	"""Which AI the next run will use, in words a person can check."""
	s = s or frappe.get_single("HQ Settings")
	if cint(s.get("simulation_mode")):
		return {"mode": "simulation", "label": _("Simulation (sample data, no AI calls)"), "provider": None, "models": [], "key_set": True}
	gemini = s.get("ai_provider") == "Google Gemini"
	models = [s.get("gemini_advanced_model"), s.get("gemini_model"), s.get("gemini_fast_model")] if gemini else [s.advanced_model, s.default_model, s.fast_model]
	models = list(dict.fromkeys(m for m in models if m))
	provider = "Google Gemini" if gemini else "Anthropic Claude"
	return {"mode": "live", "label": f"{provider} · {', '.join(models)}", "provider": provider, "models": models, "key_set": orchestrator.api_key_set(s)}


@frappe.whitelist()
def get_ai_engine():
	permissions.require_reader()
	return ai_engine()


@frappe.whitelist(methods=["POST"])
def set_simulation_mode(on):
	permissions.require_admin()
	frappe.db.set_single_value("HQ Settings", "simulation_mode", 1 if cint(on) else 0)
	frappe.clear_document_cache("HQ Settings", "HQ Settings")
	return ai_engine()
