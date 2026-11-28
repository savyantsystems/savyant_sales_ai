"""Automatic quality signals for the AI Sales Director (computed from data, not guessed by the model)."""

import frappe
from frappe.utils import cint, flt, today


def quality_signals(day=None) -> dict:
	day = day or today()
	settings = frappe.get_cached_doc("HQ Settings")
	failures = frappe.db.sql(
		"""select agent, count(*) n from `tabHQ Agent Task` where status='Failed' and creation >= %s group by agent having n >= 2""",
		(day,),
		as_dict=True,
	)
	last_errors = {
		f.agent: (frappe.db.get_value("HQ Agent Task", {"agent": f.agent, "status": "Failed", "creation": [">=", day]}, "error", order_by="creation desc") or "")[-300:]
		for f in failures
	}
	duplicates = frappe.db.sql(
		"""select count(*) from `tabHQ Agent Log` where step_type='Milestone' and content like '%%uplicate%%' and creation >= %s""",
		(day,),
	)[0][0]
	weak = frappe.get_all(
		"HQ Prospect",
		filters={"qualification_status": "Qualified", "modified": [">=", day], "buying_signal_category": ["in", ["", "Other"]]},
		fields=["name", "company_name", "buying_signal"],
		limit=10,
	)
	repeated = frappe.db.sql(
		"""select buying_signal, count(*) n from `tabHQ Prospect` where creation >= %s and ifnull(buying_signal,'')!=''
		group by buying_signal having n >= 3""",
		(day,),
		as_dict=True,
	)
	incomplete = frappe.get_all(
		"HQ Prospect",
		filters={"qualification_status": "Needs More Information", "modified": [">=", day]},
		fields=["name", "company_name"],
		limit=10,
	)
	unsupported = frappe.get_all(
		"HQ Review",
		filters={"creation": [">=", day], "unsupported_claims": ["is", "set"]},
		fields=["outreach_draft", "review_score", "review_result"],
		limit=10,
	)
	scoring_mismatch = frappe.db.sql(
		"""select p.name, p.company_name, s.total_score, s.evidence_quality_score from `tabHQ Lead Score` s
		join `tabHQ Prospect` p on p.name=s.prospect
		where s.is_latest=1 and s.creation >= %s and s.priority='HOT' and s.evidence_quality_score <= 3 limit 10""",
		(day,),
		as_dict=True,
	)
	spent = flt(frappe.db.sql("select coalesce(sum(est_cost),0) from `tabHQ Agent Task` where creation >= %s", (day,))[0][0], 4)
	budget = flt(settings.daily_budget_usd)
	return {
		"repeated_failures": [{"agent": f.agent, "failed_tasks": f.n, "last_error": last_errors.get(f.agent)} for f in failures],
		"duplicates_skipped_or_rejected": cint(duplicates),
		"qualified_with_weak_signal_category": weak,
		"repeated_signals": repeated,
		"needs_more_information": incomplete,
		"reviews_with_unsupported_claims": unsupported,
		"hot_with_weak_evidence": scoring_mismatch,
		"budget": {"spent_today": spent, "daily_budget": budget, "used_percent": round(spent / budget * 100, 1) if budget else None},
		"budget_stopped_runs_today": frappe.db.count("HQ Run", {"budget_stopped": 1, "creation": [">=", day]}),
	}
