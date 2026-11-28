"""Persistent HQ Agent Task records: every unit of agent work, with input, output, status, retries and cost."""

import json

import frappe
from frappe.utils import now_datetime, time_diff_in_seconds

from savyant_hq.utils import commit, log_event, publish, redact, truncate


def _dump(data):
	if data is None or isinstance(data, str):
		return data
	return json.dumps(data, default=str, ensure_ascii=False, indent=1)


def new_task(agent, run, task_type, input_data=None, prospect=None, draft=None, reply=None, status="Running", model=None):
	task = frappe.get_doc(
		{
			"doctype": "HQ Agent Task",
			"agent": agent,
			"run": run,
			"task_type": task_type,
			"prospect": prospect,
			"outreach_draft": draft,
			"reply": reply,
			"status": status,
			"model": model,
			"input": truncate(_dump(input_data), 20000),
			"started_on": now_datetime() if status == "Running" else None,
		}
	).insert(ignore_permissions=True)
	commit()
	publish({"type": "task", "run": run, "agent": agent, "task": task.name, "status": status, "prospect": prospect})
	return task


def finish_task(task, status, output=None, error=None, usage=None, cost=None, retry_count=None):
	task.reload()
	task.status = status
	if output is not None:
		task.output = truncate(_dump(output), 20000)
	if error:
		task.error = truncate(redact(error), 20000)
	task.ended_on = now_datetime()
	if task.started_on:
		task.duration_sec = round(time_diff_in_seconds(task.ended_on, task.started_on), 2)
	if usage is not None:
		task.tokens_in = usage.total_input
		task.tokens_out = usage.output_tokens
		task.web_searches = usage.web_searches
	if cost is not None:
		task.est_cost = cost
	if retry_count is not None:
		task.retry_count = retry_count
	task.save(ignore_permissions=True)
	commit()
	summary = error if status == "Failed" else (output if isinstance(output, str) else (_dump(output) or ""))
	log_event(
		run=task.run,
		task=task.name,
		agent=task.agent,
		step_type="Error" if status == "Failed" else "Info",
		content=f"Task {status}: {(summary or '')[:400]}",
		error_details=error if status == "Failed" else None,
	)
	publish({"type": "task", "run": task.run, "agent": task.agent, "task": task.name, "status": status, "prospect": task.prospect})
	return task


def queue_rework(agent, reason, requested_by=None, prospect=None, draft=None, run=None):
	"""A rework request from the AI Sales Director; the orchestrator picks it up on the next run."""
	if frappe.db.exists("HQ Agent Task", {"agent": agent, "task_type": "Rework", "status": "Queued", "prospect": prospect, "outreach_draft": draft}):
		return None
	task = new_task(agent, run, "Rework", {"reason": reason}, prospect=prospect, draft=draft, status="Queued")
	frappe.db.set_value("HQ Agent Task", task.name, {"rework_reason": (reason or "")[:2000], "requested_by": requested_by})
	commit()
	return task.name
