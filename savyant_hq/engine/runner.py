"""Runs one agent on one task, with full logging for the Agent Map and replay."""

import json

import frappe
from frappe.utils import cint, now_datetime, today

from savyant_hq.engine import prompts, tools
from savyant_hq.engine.llm import BudgetExceeded, estimate_cost, run_tool_loop
from savyant_hq.engine.utils import log_event, publish, truncate


def get_settings():
	return frappe.get_single("HQ Settings")


def get_agent_for(role_key):
	return frappe.db.get_value("HQ Agent", {"role_key": role_key, "enabled": 1}, "name")


def resolve_model(agent, settings):
	if agent.custom_model:
		return agent.custom_model.strip()
	if agent.model_tier == "Fast":
		return settings.fast_model or settings.default_model
	return settings.default_model or "claude-sonnet-5-5"


def build_system_prompt(agent, settings):
	values = {
		"sender_company": settings.sender_company or "our company",
		"sender_name": settings.sender_name,
		"sender_title": settings.sender_title,
		"company_pitch": settings.company_pitch or prompts.DEFAULT_PITCH,
		"icp": settings.icp_description or prompts.DEFAULT_ICP,
		"today": today(),
		"meeting_availability": settings.meeting_availability,
		"meeting_link": settings.meeting_link,
	}
	return prompts.render(prompts.GLOBAL_RULES, values) + "\n\n" + prompts.render(agent.system_prompt, values)


def _new_task(agent, run, input_text, prospect=None, reply=None, status="Running", model=None):
	task = frappe.get_doc(
		{
			"doctype": "HQ Agent Task",
			"agent": agent,
			"run": run,
			"prospect": prospect,
			"reply": reply,
			"status": status,
			"model": model,
			"input": truncate(input_text, 20000),
			"started_on": now_datetime(),
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
	publish({"type": "task", "run": run, "agent": agent, "task": task.name, "status": status, "prospect": prospect})
	return task


def _finish_task(task, status, output=None, error=None):
	task.reload()
	task.status = status
	task.output = truncate(output, 20000) if output else task.output
	task.error = truncate(error, 20000) if error else task.error
	task.ended_on = now_datetime()
	task.save(ignore_permissions=True)
	frappe.db.commit()
	log_event(run=task.run, task=task.name, agent=task.agent, step_type="Error" if status == "Failed" else "Info", content=f"Task {status}: {(output or error or '')[:500]}")
	publish({"type": "task", "run": task.run, "agent": task.agent, "task": task.name, "status": status, "prospect": task.prospect})
	return task


def run_agent(agent_name, run, input_text, prospect=None, reply=None, max_create=None, allow_over_budget=False):
	"""Run an LLM agent. Returns the HQ Agent Task. Re-raises BudgetExceeded so the pipeline can stop."""
	settings = get_settings()
	agent = frappe.get_doc("HQ Agent", agent_name)
	model = resolve_model(agent, settings)
	task = _new_task(agent.name, run, input_text, prospect=prospect, reply=reply, model=model)

	ctx = tools.ToolContext(run=run, task=task.name, agent=agent.name, prospect=prospect, reply=reply, allowed=agent.tool_list(), max_create=max_create)
	tool_schemas = tools.build_tool_schemas(agent.tool_list(), settings)

	def on_event(kind, data):
		if kind == "llm":
			log_event(run, task.name, agent.name, "LLM", content=data.get("text") or "(thinking / calling tools)", tokens_in=data["tokens_in"], tokens_out=data["tokens_out"])
		elif kind == "tool_call":
			log_event(run, task.name, agent.name, "Tool Call", tool_name=data["name"], content=json.dumps(data.get("input"), default=str, ensure_ascii=False))
		elif kind == "tool_result":
			log_event(run, task.name, agent.name, "Error" if data.get("is_error") else "Tool Result", tool_name=data["name"], content=data["result"])

	def execute_tool(name, args):
		return tools.execute(ctx, name, args)

	usage = {"input_tokens": 0, "output_tokens": 0, "web_searches": 0}
	status, output, error, budget_error = "Completed", None, None, None
	try:
		output, usage = run_tool_loop(
			settings=settings,
			model=model,
			system=build_system_prompt(agent, settings),
			user_message=input_text,
			tools=tool_schemas,
			execute_tool=execute_tool,
			on_event=on_event,
			max_iterations=cint(settings.max_iterations) or 14,
			max_tokens=cint(settings.max_tokens) or 4096,
			allow_over_budget=allow_over_budget,
		)
	except BudgetExceeded as e:
		status, error, budget_error = "Skipped", str(e), e
		usage = getattr(e, "usage", usage)
	except Exception:
		frappe.db.rollback()
		status, error = "Failed", frappe.get_traceback()

	task.reload()
	task.tokens_in = usage["input_tokens"]
	task.tokens_out = usage["output_tokens"]
	task.web_searches = usage["web_searches"]
	task.est_cost = estimate_cost(settings, usage["input_tokens"], usage["output_tokens"], usage["web_searches"])
	task.save(ignore_permissions=True)
	_finish_task(task, status, output=output, error=error)
	if budget_error:
		raise budget_error
	return task


def start_rule_task(agent_name, run, input_text):
	return _new_task(agent_name, run, input_text, model="rule")


def finish_rule_task(task, output, failed=False):
	return _finish_task(task, "Failed" if failed else "Completed", output=output)
