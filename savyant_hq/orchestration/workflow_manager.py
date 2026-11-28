"""Where each record is in the workflow. The pipeline is state-based: every stage picks up the records
waiting for it, so a failed or interrupted run simply continues on the next run."""

import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime


def limit(settings, run_limit=None, default=None):
	return cint(run_limit) or cint(settings.test_batch_limit) or cint(default) or cint(settings.batch_size) or 25


SIM_LIKE = "[SIM]%"


def live_filter(filters: dict) -> dict:
	"""In live mode, never send simulation sample companies to a real AI provider (and vice versa)."""
	sim = frappe.db.get_single_value("HQ Settings", "simulation_mode")
	filters["company_name"] = ["like", SIM_LIKE] if sim else ["not like", SIM_LIKE]
	return filters


def prospects_to_qualify(n):
	return frappe.get_all("HQ Prospect", filters=live_filter({"qualification_status": "Pending", "do_not_contact": 0}), pluck="name", order_by="creation asc", limit=n)


def prospects_to_score(n):
	return frappe.get_all("HQ Prospect", filters=live_filter({"qualification_status": "Qualified", "scored": 0, "do_not_contact": 0}), pluck="name", order_by="creation asc", limit=n)


def _live_drafts(filters, n):
	rows = frappe.get_all("HQ Outreach Draft", filters=filters, fields=["name", "prospect"], order_by="creation asc", limit=n * 4)
	ok = set(frappe.get_all("HQ Prospect", filters=live_filter({"name": ["in", [r.prospect for r in rows] or [""]]}), pluck="name"))
	return [r.name for r in rows if r.prospect in ok][:n]


def drafts_to_review(n):
	return _live_drafts({"status": "Draft", "agent4_status": "Pending Review"}, n)


def drafts_to_revise(n):
	return _live_drafts({"status": "Draft", "agent4_status": "Revision Required", "draft_type": "First Touch"}, n)


def crm_candidates(n=50):
	return frappe.get_all(
		"HQ Prospect",
		filters={"qualification_status": "Qualified", "scored": 1, "erpnext_lead": ["is", "not set"], "priority": ["in", ["HOT", "WARM"]]},
		pluck="name",
		limit=n,
	)


def queued_rework():
	return frappe.get_all("HQ Agent Task", filters={"task_type": "Rework", "status": "Queued"}, fields=["name", "agent", "prospect", "outreach_draft", "rework_reason"], order_by="creation asc", limit=20)


def followups_due(settings, n):
	max_fu = cint(settings.max_followups) if settings.max_followups is not None else 2
	wait_until = add_to_date(now_datetime(), days=-(cint(settings.followup_after_days) or 4))
	due = []
	for p in frappe.get_all("HQ Prospect", filters={"status": "Contacted", "do_not_contact": 0}, pluck="name", order_by="last_contacted_on asc", limit=n * 3):
		sent = frappe.get_all("HQ Outreach Draft", filters={"prospect": p, "status": "Sent"}, fields=["sent_on", "channel"], order_by="sent_on desc")
		if not sent or not sent[0].sent_on or get_datetime(sent[0].sent_on) > wait_until:
			continue
		if frappe.db.exists("HQ Outreach Draft", {"prospect": p, "status": ["in", ["Draft", "Pending Approval", "Approved"]]}):
			continue
		count = len(sent)
		if count > max_fu:
			frappe.db.set_value("HQ Prospect", p, "status", "No Response")
			continue
		due.append({"prospect": p, "n": count, "channel": sent[-1].channel, "last": count == max_fu})
		if len(due) >= n:
			break
	return due


def replies_to_classify(n):
	return frappe.get_all("HQ Reply", filters={"classification": ["in", ["", None]]}, pluck="name", limit=n)


def replies_to_answer(n):
	rows = frappe.get_all("HQ Reply", filters={"classification": ["in", ["Interested", "Question"]], "response_drafted": 0}, fields=["name", "prospect"], limit=n)
	return [r.name for r in rows if not frappe.db.get_value("HQ Prospect", r.prospect, "do_not_contact")]
