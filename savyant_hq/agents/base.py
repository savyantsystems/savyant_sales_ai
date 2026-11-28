"""BaseAgent: one Claude call-loop per task, with the budget gate, retries, logging, cost and schema checks.

Each of the five agents subclasses this with its own prompt, tools, schemas and persistence rules.
"""

import json
import time

import frappe
import jsonschema
from frappe.utils import today

from savyant_hq.agents import prompts, tools
from savyant_hq.ai import cost_manager, model_manager
from savyant_hq.ai.anthropic_client import ClaudeAPIError, ConfigError, TransientAPIError, run_tool_loop
from savyant_hq.ai.token_tracker import Usage
from savyant_hq.orchestration import agent_registry, task_manager
from savyant_hq.utils import log_event, milestone


class AgentUnavailable(Exception):
	pass


def knowledge_base_text() -> str:
	items = frappe.get_all("HQ Knowledge Item", filters={"active": 1}, fields=["category", "title", "content"], order_by="category asc, sequence asc, title asc")
	if not items:
		return "(The knowledge base is empty. Introduce the company only by name and the one-line summary above; claim nothing else.)"
	return "\n\n".join(f"[{i.category}] {i.title}\n{i.content}" for i in items)


class BaseAgent:
	role_key = ""
	task_type = "Other"

	def __init__(self, run=None):
		self.run = run
		self.settings = frappe.get_single("HQ Settings")
		name = agent_registry.agent_name(self.role_key)
		if not name:
			raise AgentUnavailable(f"Agent '{self.role_key}' is disabled or missing")
		self.agent = frappe.get_doc("HQ Agent", name)

	# ------------------------------------------------------------ prompt

	def prompt_values(self) -> dict:
		s = self.settings
		from savyant_hq.sales import lead_scoring

		max_emp = s.max_employee_count or 100
		return {
			"sender_company": s.sender_company or "Savyant Systems",
			"sender_name": s.sender_name,
			"sender_title": s.sender_title,
			"company_pitch": s.company_pitch or prompts.DEFAULT_PITCH,
			"icp": prompts.render(s.icp_description or prompts.DEFAULT_ICP, {"max_employees": max_emp}),
			"max_employees": max_emp,
			"today": today(),
			"tone": s.outreach_tone or "Consultative",
			"weights": lead_scoring.weights_text(s),
			"review_threshold": s.review_threshold or 75,
			"meeting_availability": s.meeting_availability,
			"meeting_link": s.meeting_link,
			"max_rework": 5,
		}

	def system_prompt(self) -> str:
		values = self.prompt_values()
		if "{knowledge_base}" in (self.agent.system_prompt or ""):
			values["knowledge_base"] = knowledge_base_text()
		return prompts.render(prompts.GLOBAL_RULES, values) + "\n\n" + prompts.render(self.agent.system_prompt, values)

	def output_schema(self):
		try:
			return json.loads(self.agent.output_schema) if self.agent.output_schema else None
		except ValueError:
			frappe.throw(f"Output Schema of {self.agent.name} is not valid JSON")

	def input_schema(self):
		try:
			return json.loads(self.agent.input_schema) if self.agent.input_schema else None
		except ValueError:
			return None

	# ------------------------------------------------------------ execution

	def execute(self, input_data: dict, *, instructions="", prospect=None, draft=None, reply=None, output_schema="default", task_type=None):
		"""Run one task. Returns (task_doc, result). result is the validated submit_result data (or None)."""
		schema = self.output_schema() if output_schema == "default" else output_schema
		in_schema = self.input_schema()
		if in_schema:
			errors = list(jsonschema.Draft202012Validator(in_schema).iter_errors(input_data))
			if errors:
				raise ValueError(f"Invalid input for {self.agent.name}: {errors[0].message}")

		cost_manager.check_budget(self.settings, self.run, self.agent.name)
		model = "simulation" if self.settings.get("simulation_mode") else model_manager.resolve_model(self.agent, self.settings)
		if not model:
			raise ClaudeAPIError("No Claude model configured in HQ Settings")
		task = task_manager.new_task(self.agent.name, self.run, task_type or self.task_type, input_data, prospect=prospect, draft=draft, reply=reply, model=model)
		ctx = tools.ToolContext(run=self.run, task=task.name, agent=self.agent.name, prospect=prospect, draft=draft, reply=reply, allowed=self.agent.tool_list(), output_schema=schema)
		tool_schemas = tools.build_tool_schemas(self.agent.tool_list(), self.settings, model, schema)
		user_message = f"{instructions}\n\nTask input (JSON):\n{json.dumps(input_data, default=str, ensure_ascii=False, indent=1)}".strip()

		def on_event(kind, data):
			if kind == "llm":
				log_event(self.run, task.name, self.agent.name, "LLM", content=data.get("text") or "(thinking / calling tools)", tokens_in=data["tokens_in"], tokens_out=data["tokens_out"], duration_ms=data.get("duration_ms"))
			elif kind == "tool_call":
				log_event(self.run, task.name, self.agent.name, "Tool Call", tool_name=data["name"], content=json.dumps(data.get("input"), default=str, ensure_ascii=False)[:2000])
			elif kind == "tool_result":
				log_event(self.run, task.name, self.agent.name, "Error" if data.get("is_error") else "Tool Result", tool_name=data["name"], content=data["result"][:4000], duration_ms=data.get("duration_ms"))
			elif kind == "info":
				log_event(self.run, task.name, self.agent.name, "Info", content=data.get("text"))

		total = Usage()
		retries = model_manager.retry_limit_for(self.agent, self.settings)
		attempt, result, text, error, status = 0, None, "", None, "Completed"
		while True:
			try:
				result, text, usage = run_tool_loop(
					settings=self.settings,
					model=model,
					system=self.system_prompt(),
					user_message=user_message,
					tools=tool_schemas,
					execute_tool=lambda name, args: tools.execute(ctx, name, args),
					on_event=on_event,
					max_iterations=self.settings.max_iterations or 16,
					max_tokens=model_manager.max_tokens_for(self.agent, self.settings),
					effort=self.agent.effort or None,
					temperature=model_manager.temperature_for(self.agent, model),
				)
				_merge(total, usage)
				break
			except TransientAPIError as e:
				_merge(total, getattr(e, "usage", None))
				if attempt >= retries:
					status, error = "Failed", f"{e} (after {attempt} retries)"
					break
				attempt += 1
				log_event(self.run, task.name, self.agent.name, "Info", content=f"Transient API error, retry {attempt}/{retries}: {e}")
				try:
					cost_manager.check_budget(self.settings, self.run, self.agent.name)  # retries never bypass the budget
				except cost_manager.BudgetExceeded as be:
					status, error = "Skipped", str(be)
					break
				if not frappe.flags.in_test:
					time.sleep(min(60, 5 * 2**attempt))
			except cost_manager.BudgetExceeded as e:
				_merge(total, getattr(e, "usage", None))
				status, error = "Skipped", str(e)
				break
			except ConfigError as e:
				status, error = "Blocked", f"Setup needed: {e}"
				break
			except Exception as e:
				_merge(total, getattr(e, "usage", None))
				status, error = "Failed", (str(e) if isinstance(e, ClaudeAPIError) else frappe.get_traceback())
				break

		if status == "Completed" and schema and result is None:
			status, error = "Failed", "The agent finished without submitting a valid result.\n" + (text or "")[:2000]
		cost = cost_manager.estimate_cost(self.settings, model, total)
		task_manager.finish_task(task, status, output=result if result is not None else text, error=error, usage=total, cost=cost, retry_count=attempt)
		return task, (result if status == "Completed" else None)

	def milestone(self, message, task=None):
		milestone(self.run, self.agent.name, message, task)


def _merge(total: Usage, u):
	if not u:
		return
	for f in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "web_searches", "turns"):
		setattr(total, f, getattr(total, f) + getattr(u, f, 0))
