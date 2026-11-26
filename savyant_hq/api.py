"""Whitelisted endpoints for the Agent Map page and the settings form."""

import frappe
from frappe import _
from frappe.utils import today

from savyant_hq.engine import pipeline
from savyant_hq.engine.tools import pipeline_stats
from savyant_hq.engine.utils import has_hq_role


def _check():
	if not has_hq_role():
		frappe.throw(_("Not permitted"), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def run_now():
	_check()
	return pipeline.start_run("Manual")


@frappe.whitelist()
def get_map_data():
	_check()
	agents = frappe.get_all(
		"HQ Agent",
		fields=["name", "agent_name", "role_key", "agent_type", "enabled", "sequence", "tools", "description", "model_tier"],
		order_by="sequence asc",
	)
	task_counts = frappe.db.sql(
		"""select agent, status, count(*) from `tabHQ Agent Task`
		where creation >= %s group by agent, status""",
		(today(),),
	)
	counts = {}
	for agent, status, n in task_counts:
		counts.setdefault(agent, {})[status] = n

	all_tools = set()
	for a in agents:
		a["tool_list"] = [t.strip() for t in (a.tools or "").replace("\n", ",").split(",") if t.strip()]
		all_tools.update(a["tool_list"])
		a["today"] = counts.get(a.name, {})

	runs = frappe.get_all(
		"HQ Run",
		fields=["name", "status", "trigger", "started_on", "ended_on", "est_cost", "tasks_completed", "tasks_failed"],
		order_by="creation desc",
		limit=15,
	)
	active = next((r.name for r in runs if r.status in ("Queued", "Running")), None)
	return {"agents": agents, "tools": sorted(all_tools), "stats": pipeline_stats(24), "runs": runs, "active_run": active}


@frappe.whitelist()
def get_run_logs(run):
	_check()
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
