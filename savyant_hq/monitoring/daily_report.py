"""The morning brief: exact numbers computed here, narrative and recommendations from Agent 5."""

import json

import frappe
from frappe.utils import cint, escape_html, flt, today

from savyant_hq.monitoring import analytics


def collect(run=None) -> dict:
	ov = analytics.overview("today")
	dist = analytics.distribution("today")
	top = frappe.get_all(
		"HQ Prospect",
		filters={"qualification_status": "Qualified", "do_not_contact": 0},
		fields=["name", "company_name", "region", "country", "industry_category", "buying_signal", "fit_score", "priority", "conversion_probability", "current_erp"],
		order_by="fit_score desc, modified desc",
		limit=10,
	)
	ready = frappe.get_all(
		"HQ Outreach Draft",
		filters={"status": "Pending Approval"},
		fields=["name", "prospect", "draft_type", "subject", "review_score", "agent4_status"],
		order_by="review_score desc",
		limit=25,
	)
	for d in ready:
		d["company"] = frappe.db.get_value("HQ Prospect", d.prospect, "company_name")
	rejected = frappe.get_all(
		"HQ Outreach Draft",
		filters={"status": "Rejected", "modified": [">=", today()]},
		fields=["name", "prospect", "reject_reason"],
		limit=15,
	)
	perf = frappe.get_all(
		"HQ Agent Performance",
		filters={"reporting_date": today()},
		fields=["agent", "total_tasks", "successful_tasks", "failed_tasks", "success_rate", "avg_execution_time", "token_consumption", "api_cost", "quality_score"],
	)
	pending = {
		"drafts_waiting_human_approval": ov["pending_approval"],
		"drafts_in_agent_review": ov["in_review"],
		"prospects_waiting_qualification": frappe.db.count("HQ Prospect", {"qualification_status": "Pending"}),
		"prospects_needing_more_information": frappe.db.count("HQ Prospect", {"qualification_status": "Needs More Information"}),
		"queued_rework_tasks": frappe.db.count("HQ Agent Task", {"task_type": "Rework", "status": "Queued"}),
	}
	shortfall = None
	if ov["qualified_today"] < ov["daily_target"]:
		notes = frappe.get_all("HQ Agent Task", filters={"run": run, "task_type": "Discovery"}, pluck="output") if run else []
		reasons = []
		for n in notes:
			try:
				s = json.loads(n or "{}").get("shortfall_note")
				if s:
					reasons.append(s)
			except ValueError:
				pass
		shortfall = f"{ov['qualified_today']} of {ov['daily_target']} qualified leads today." + (" " + " ".join(reasons)[:800] if reasons else "")
	return {"date": today(), "overview": ov, "distribution": dist, "top_prospects": top, "ready_for_approval": ready, "rejected_drafts": rejected, "agent_performance": perf, "pending": pending, "shortfall": shortfall}


def _table(headers, rows):
	h = "".join(f"<th>{escape_html(str(x))}</th>" for x in headers)
	b = "".join("<tr>" + "".join(f"<td>{escape_html(str(c if c is not None else '-'))}</td>" for c in r) + "</tr>" for r in rows)
	return f"<table border='1' cellpadding='4' cellspacing='0'><tr>{h}</tr>{b}</table>"


def render_html(m: dict, narrative: dict) -> str:
	ov = m["overview"]
	parts = [f"<h3>{escape_html(narrative.get('headline') or 'Morning brief')}</h3>"]
	if ov["dry_run"]:
		parts.append("<p><b>Dry Run is ON: no emails are being sent.</b></p>")
	if narrative.get("executive_summary"):
		parts.append(f"<p>{escape_html(narrative['executive_summary'])}</p>")
	f = ov["funnel"]
	parts.append("<h4>Today</h4>" + _table(
		["Discovered", "Qualified", "Rejected", "Needs info", "HOT", "WARM", "LOW", "Drafts", "Waiting approval", "AI cost (USD)", "Tokens"],
		[[f["Discovered"], f"{f['Qualified']} / target {ov['daily_target']}", ov["rejected"], ov["needs_info"], ov["hot"], ov["warm"], ov["low"], f["Draft Generated"], ov["pending_approval"], f"{ov['spent_today']:.2f}", ov["tokens"]]],
	))
	if m.get("shortfall"):
		parts.append(f"<p><b>Shortfall:</b> {escape_html(m['shortfall'])}</p>")
	d = m["distribution"]
	parts.append("<h4>By region</h4>" + _table(["Region", "Discovered", "Qualified", "Rejected", "HOT"], [[k, v["discovered"], v["qualified"], v["rejected"], v["hot"]] for k, v in d["region"].items()]))
	parts.append("<h4>By industry</h4>" + _table(["Industry", "Discovered", "Qualified"], [[k, v["discovered"], v["qualified"]] for k, v in d["industry"].items() if v["discovered"]] or [["-", 0, 0]]))
	parts.append("<h4>ERP opportunity</h4>" + _table(["ERP", "Discovered", "Qualified"], [[k, v["discovered"], v["qualified"]] for k, v in d["erp"].items() if v["discovered"]] or [["-", 0, 0]]))
	parts.append("<h4>Top 10 prospects</h4>" + _table(["Company", "Region", "Signal", "Score", "Priority", "Est. conversion %"], [[p.company_name, p.region, p.buying_signal, p.fit_score, p.priority, p.conversion_probability] for p in m["top_prospects"]] or [["-"] * 6]))
	parts.append("<h4>Drafts waiting for your approval</h4>" + _table(["Draft", "Company", "Type", "Review score", "Agent 4"], [[r.name, r.company, r.draft_type, r.review_score, r.agent4_status] for r in m["ready_for_approval"]] or [["-"] * 5]))
	if m["rejected_drafts"]:
		parts.append("<h4>Rejected drafts</h4>" + _table(["Draft", "Prospect", "Reason"], [[r.name, r.prospect, (r.reject_reason or "")[:200]] for r in m["rejected_drafts"]]))
	parts.append("<h4>Agent performance</h4>" + _table(["Agent", "Tasks", "OK", "Failed", "Success %", "Avg s", "Tokens", "Cost USD", "Quality %"], [[a.agent, a.total_tasks, a.successful_tasks, a.failed_tasks, a.success_rate, a.avg_execution_time, a.token_consumption, flt(a.api_cost, 4), a.quality_score] for a in m["agent_performance"]] or [["-"] * 9]))
	parts.append("<h4>Pending</h4>" + _table(["Item", "Count"], [[k.replace("_", " "), v] for k, v in m["pending"].items()]))
	if narrative.get("recommended_actions"):
		parts.append("<h4>Recommended actions</h4><ul>" + "".join(f"<li>{escape_html(a)}</li>" for a in narrative["recommended_actions"]) + "</ul>")
	if narrative.get("quality_findings"):
		parts.append("<h4>Quality findings</h4><ul>" + "".join(f"<li>[{escape_html(q.get('severity', ''))}] {escape_html(q.get('agent_code', ''))} {escape_html(q.get('reference') or '')}: {escape_html(q.get('reason', ''))}</li>" for q in narrative["quality_findings"]) + "</ul>")
	return "\n".join(parts)


def save_brief(m: dict, narrative: dict, run=None):
	ov = m["overview"]
	fmt = lambda obj: json.dumps(obj, default=str, indent=1)  # noqa: E731
	doc = frappe.get_doc(
		{
			"doctype": "HQ Daily Brief",
			"brief_date": today(),
			"run": run,
			"headline": (narrative.get("headline") or f"{ov['qualified_today']} qualified leads today")[:140],
			"daily_target": ov["daily_target"],
			"total_discovered": ov["funnel"]["Discovered"],
			"total_qualified": ov["funnel"]["Qualified"],
			"total_rejected": ov["rejected"],
			"ai_cost": ov["spent_today"],
			"ai_tokens": cint(ov["tokens"]),
			"region_summary": fmt(m["distribution"]["region"]),
			"industry_summary": fmt(m["distribution"]["industry"]),
			"erp_summary": fmt(m["distribution"]["erp"]),
			"top_prospects": fmt(m["top_prospects"]),
			"agent_performance": fmt(m["agent_performance"]),
			"draft_summary": fmt({"ready": m["ready_for_approval"], "rejected": m["rejected_drafts"]}),
			"pending_actions": fmt(m["pending"]),
			"recommended_actions": "\n".join(narrative.get("recommended_actions") or []),
			"shortfall_note": m.get("shortfall"),
			"content": render_html(m, narrative),
		}
	).insert(ignore_permissions=True)
	return doc
