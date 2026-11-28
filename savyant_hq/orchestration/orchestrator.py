"""Central orchestration engine. Agents never call each other; this module moves work between them.

START -> settings -> budget -> Agent 1 discover (per region) -> dedupe -> Agent 2 qualify -> Agent 3 score
& draft -> (auxiliary: follow-ups, replies) -> Agent 4 review <-> Agent 3 revisions (bounded) -> human
approval queue -> ERPNext CRM sync -> Agent 5 monitor & report -> END
"""

import math

import frappe
from frappe.utils import add_to_date, cint, flt, get_time, now_datetime, today

from savyant_hq.agents.base import AgentUnavailable
from savyant_hq.ai import cost_manager
from savyant_hq.integrations import erpnext_crm
from savyant_hq.orchestration import agent_registry, workflow_manager
from savyant_hq.sales import qualification
from savyant_hq.utils import commit, log_event, publish

STALE_HOURS = 6
OVERSAMPLE = 2.5  # candidates needed per qualified lead (some fail qualification)


# ------------------------------------------------------------------ scheduling


def scheduler_tick():
	"""Every 10 minutes: start today's scheduled run once the configured time has passed."""
	s = frappe.get_single("HQ Settings")
	if not cint(s.run_enabled):
		return
	now = now_datetime()
	if not cint(s.run_on_weekends) and now.weekday() >= 5:
		return
	if now.time() < get_time(s.run_at or "07:00:00"):
		return
	if frappe.db.exists("HQ Run", {"trigger": "Scheduled", "creation": [">=", today()]}):
		return
	start_run("Scheduled")


def _close_stale_runs():
	for name in frappe.get_all("HQ Run", filters={"status": ["in", ["Queued", "Running"]], "modified": ["<", add_to_date(now_datetime(), hours=-STALE_HOURS)]}, pluck="name"):
		frappe.db.set_value("HQ Run", name, {"status": "Failed", "summary": "Marked failed: no progress for 6 hours (worker stopped?). Work continues on the next run."})


def api_key_set(settings=None) -> bool:
	settings = settings or frappe.get_single("HQ Settings")
	field = "gemini_api_key" if settings.get("ai_provider") == "Google Gemini" else "anthropic_api_key"
	return bool(settings.get_password(field, raise_exception=False))


def active_run():
	return frappe.db.get_value("HQ Run", {"status": ["in", ["Queued", "Running"]]}, "name")


def start_run(trigger="Manual", regions=None, limit=None):
	"""Queue a run unless one is already queued or running (no overlapping runs)."""
	_close_stale_runs()
	running = active_run()
	if running:
		return running
	run = frappe.get_doc(
		{"doctype": "HQ Run", "trigger": trigger, "status": "Queued", "run_date": today(), "regions": ", ".join(regions) if regions else None, "limit_per_stage": cint(limit) or None}
	).insert(ignore_permissions=True)
	commit()
	frappe.enqueue("savyant_hq.orchestration.orchestrator.execute_run", run=run.name, queue="long", timeout=6 * 3600, enqueue_after_commit=False)
	publish({"type": "run", "run": run.name, "status": "Queued"})
	return run.name


# ------------------------------------------------------------------ run


class RunContext:
	def __init__(self, run_doc):
		self.run = run_doc.name
		self.settings = frappe.get_single("HQ Settings")
		enabled = qualification.enabled_regions(self.settings)
		chosen = [r.strip() for r in (run_doc.regions or "").split(",") if r.strip()]
		self.regions = [r for r in chosen if r in enabled] if chosen else enabled
		self.limit = cint(run_doc.limit_per_stage) or None
		self.trigger = run_doc.trigger
		self.budget_hit = False
		self.errors = []
		self.counts = {"discovered": 0, "qualified": 0, "rejected": 0, "needs_info": 0, "scored": 0, "drafts": 0, "reviews": 0, "approval_queue": 0}

	def n(self, default=None):
		return workflow_manager.limit(self.settings, self.limit, default)


def _agent(role, ctx):
	try:
		return agent_registry.get(role, run=ctx.run)
	except AgentUnavailable:
		return None


def stage_discover(ctx):
	agent = _agent("lead_hunter", ctx)
	if not agent or not ctx.regions:
		log_event(ctx.run, content="Discovery skipped: Lead Hunter disabled or no region enabled")
		return
	target = cint(ctx.settings.daily_lead_target) or 10
	qualified_today = frappe.db.count("HQ Prospect", workflow_manager.live_filter({"qualification_status": "Qualified", "modified": [">=", today()]}))
	waiting = frappe.db.count("HQ Prospect", workflow_manager.live_filter({"qualification_status": "Pending"}))
	scheduled = ctx.trigger == "Scheduled"
	need = max(0, target - qualified_today)
	if scheduled and need == 0:
		log_event(ctx.run, agent=agent.agent.name, content=f"Daily target reached ({qualified_today}/{target}); discovery skipped")
		return
	candidates = max(0, math.ceil(need * OVERSAMPLE) - waiting) if scheduled else (cint(ctx.settings.leads_per_run) or 12) * len(ctx.regions)
	if candidates == 0:
		log_event(ctx.run, agent=agent.agent.name, content=f"{waiting} candidates already waiting for qualification; discovery skipped")
		return
	per_region = min(cint(ctx.settings.leads_per_run) or 12, max(1, math.ceil(candidates / len(ctx.regions))))
	if ctx.limit:
		per_region = min(per_region, ctx.limit)
	for region in ctx.regions:
		stats = agent.discover(region, per_region)
		ctx.counts["discovered"] += stats["discovered"]


def stage_rework(ctx):
	"""Rework requested by the AI Sales Director: put the record back into the right queue."""
	for t in workflow_manager.queued_rework():
		role = frappe.db.get_value("HQ Agent", t.agent, "role_key")
		if role == "lead_qualifier" and t.prospect:
			frappe.db.set_value("HQ Prospect", t.prospect, {"qualification_status": "Pending", "status": "Discovered", "verified": 0})
		elif role == "vp_sales" and t.prospect:
			frappe.db.set_value("HQ Prospect", t.prospect, "scored", 0)
		elif role == "senior_reviewer" and t.outreach_draft and frappe.db.get_value("HQ Outreach Draft", t.outreach_draft, "status") in ("Draft", "Pending Approval"):
			d = frappe.get_doc("HQ Outreach Draft", t.outreach_draft)
			d.flags.agent_update = True
			d.status, d.agent4_status = "Draft", "Pending Review"
			d.save(ignore_permissions=True)
		frappe.db.set_value("HQ Agent Task", t.name, {"status": "Completed", "output": f"Re-queued for {role}", "run": ctx.run})
		log_event(ctx.run, agent=t.agent, step_type="Milestone", content=f"Rework re-queued for {t.agent}: {t.prospect or t.outreach_draft} ({(t.rework_reason or '')[:150]})")
	commit()


def stage_qualify(ctx):
	agent = _agent("lead_qualifier", ctx)
	if not agent:
		return
	for p in workflow_manager.prospects_to_qualify(ctx.n()):
		out = agent.qualify(p)
		v = out.get("verdict")
		ctx.counts["qualified"] += v == "QUALIFIED"
		ctx.counts["rejected"] += v == "REJECTED"
		ctx.counts["needs_info"] += v == "NEEDS MORE INFORMATION"


def stage_score(ctx):
	agent = _agent("vp_sales", ctx)
	if not agent:
		return
	for p in workflow_manager.prospects_to_score(ctx.n()):
		out = agent.score(p)
		ctx.counts["scored"] += bool(out.get("scored"))
		ctx.counts["drafts"] += bool(out.get("draft"))


def stage_auxiliary(ctx):
	n = ctx.n()
	fu = _agent("followup_manager", ctx)
	if fu:
		for item in workflow_manager.followups_due(ctx.settings, n):
			fu.followup(item["prospect"], item["n"], item["channel"], item["last"])
	rc = _agent("reply_classifier", ctx)
	if rc:
		for r in workflow_manager.replies_to_classify(n * 2):
			rc.classify(r)
	ms = _agent("meeting_scheduler", ctx)
	if ms:
		for r in workflow_manager.replies_to_answer(n):
			ms.respond(r)


def stage_review(ctx):
	"""Agent 4 reviews; Agent 3 revises; repeat until every draft is approved, rejected or sent for manual review."""
	reviewer, writer = _agent("senior_reviewer", ctx), _agent("vp_sales", ctx)
	if not reviewer:
		return
	max_rounds = (cint(ctx.settings.max_revisions) if ctx.settings.max_revisions is not None else 2) + 1
	for _round in range(max_rounds + 1):
		pending = workflow_manager.drafts_to_review(ctx.n())
		for d in pending:
			out = reviewer.review(d)
			ctx.counts["reviews"] += out.get("result") is not None
			ctx.counts["approval_queue"] += out.get("result") == "APPROVED"
		to_revise = workflow_manager.drafts_to_revise(ctx.n()) if writer else []
		for d in to_revise:
			writer.revise(d)
		if not pending and not to_revise:
			break


def stage_crm(ctx):
	if not erpnext_crm.available() or ctx.settings.get("simulation_mode"):
		return
	created = 0
	for name in workflow_manager.crm_candidates():
		try:
			lead = erpnext_crm.sync_prospect(frappe.get_doc("HQ Prospect", name))
			if lead:
				created += 1
				log_event(ctx.run, step_type="Milestone", tool_name="erpnext_crm", content=f"ERPNext Lead {lead} created/updated for {name}")
		except Exception:
			log_event(ctx.run, step_type="Error", tool_name="erpnext_crm", content=f"{name}: CRM sync failed", error_details=frappe.get_traceback())
	commit()


def stage_director(ctx):
	agent = _agent("sales_director", ctx)
	if agent:
		agent.monitor(use_ai=not ctx.budget_hit)


AI_STAGES = [("discover", stage_discover), ("rework", stage_rework), ("qualify", stage_qualify), ("score", stage_score), ("auxiliary", stage_auxiliary), ("review", stage_review)]
FINAL_STAGES = [("crm", stage_crm), ("director", stage_director)]


def _run_stage(ctx, key, fn):
	publish({"type": "stage", "run": ctx.run, "stage": key})
	try:
		fn(ctx)
	except cost_manager.BudgetExceeded as e:
		ctx.budget_hit = True
		log_event(ctx.run, step_type="Budget", content=f"{key}: {e}")
	except Exception:
		ctx.errors.append(key)
		log_event(ctx.run, step_type="Error", content=f"Stage {key} failed; the rest of the run continues", error_details=frappe.get_traceback())


def execute_run(run):
	doc = frappe.get_doc("HQ Run", run)
	other = frappe.db.get_value("HQ Run", {"status": "Running", "name": ["!=", run]}, "name")
	if other:
		doc.db_set({"status": "Skipped", "summary": f"Another run ({other}) was already running"})
		commit()
		return
	doc.db_set({"status": "Running", "started_on": now_datetime()})
	commit()
	publish({"type": "run", "run": run, "status": "Running"})
	ctx = RunContext(doc)
	log_event(run, content=f"Run {run} started ({doc.trigger}); regions: {', '.join(ctx.regions) or 'none'}")

	if not api_key_set(ctx.settings) and not ctx.settings.get("simulation_mode"):
		msg = f"{ctx.settings.get('ai_provider') or 'Anthropic Claude'} API key is not set in HQ Settings › AI Provider. Add it and run again."
		log_event(run, step_type="Error", content=msg)
		doc.db_set({"status": "Failed", "summary": msg, "ended_on": now_datetime()})
		commit()
		publish({"type": "run", "run": run, "status": "Failed"})
		return

	try:
		cost_manager.check_budget(ctx.settings, run)
	except cost_manager.BudgetExceeded:
		ctx.budget_hit = True

	for key, fn in AI_STAGES:
		if ctx.budget_hit:
			break
		_run_stage(ctx, key, fn)
	for key, fn in FINAL_STAGES:
		_run_stage(ctx, key, fn)
	finalize(doc, ctx)


def finalize(doc, ctx):
	totals = frappe.db.sql(
		"""select coalesce(sum(tokens_in),0), coalesce(sum(tokens_out),0), coalesce(sum(est_cost),0),
		sum(status='Completed'), sum(status='Failed') from `tabHQ Agent Task` where run=%s""",
		(doc.name,),
	)[0]
	doc.reload()
	c = ctx.counts
	doc.update(
		{
			"tokens_in": cint(totals[0]),
			"tokens_out": cint(totals[1]),
			"est_cost": flt(totals[2], 4),
			"tasks_completed": cint(totals[3]),
			"tasks_failed": cint(totals[4]),
			"total_discovered": c["discovered"],
			"total_qualified": c["qualified"],
			"total_rejected": c["rejected"],
			"total_needs_info": c["needs_info"],
			"total_scored": c["scored"],
			"total_drafts": c["drafts"],
			"total_reviews": c["reviews"],
			"total_approval_queue": c["approval_queue"],
			"budget_stopped": 1 if ctx.budget_hit else doc.budget_stopped,
			"status": "Budget Stopped" if ctx.budget_hit else ("Completed with Errors" if ctx.errors or cint(totals[4]) else "Completed"),
			"summary": f"Stages with errors: {', '.join(ctx.errors)}" if ctx.errors else "",
			"ended_on": now_datetime(),
		}
	)
	doc.save(ignore_permissions=True)
	commit()
	log_event(doc.name, content=f"Run {doc.name} finished: {doc.status}")
	publish({"type": "run", "run": doc.name, "status": doc.status})


# ------------------------------------------------------------------ out-of-run jobs


def revise_and_review(draft):
	"""An approver asked for a revision: Agent 3 revises, Agent 4 reviews again (bounded by max revisions)."""
	writer, reviewer = agent_registry.get("vp_sales"), agent_registry.get("senior_reviewer")
	try:
		if writer:
			writer.revise(draft)
		if reviewer and frappe.db.get_value("HQ Outreach Draft", draft, "agent4_status") == "Pending Review":
			reviewer.review(draft)
	except cost_manager.BudgetExceeded:
		log_event(content=f"Revision of {draft} postponed: daily AI budget reached")


def classify_reply_now(reply):
	agent = agent_registry.get("reply_classifier")
	if not agent:
		return
	if frappe.db.get_value("HQ Reply", reply, "classification"):
		return
	try:
		agent.classify(reply)
	except cost_manager.BudgetExceeded:
		pass  # the next run picks it up
