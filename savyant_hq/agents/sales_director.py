"""Agent 5 - AI Sales Director: monitoring, quality control, rework requests and the morning brief.

It does not redo other agents' work and has no tool that can change prompts, ICP, scoring or settings.
"""

import frappe
from frappe.utils import cint, today

from savyant_hq.agents.base import BaseAgent
from savyant_hq.ai import cost_manager
from savyant_hq.monitoring import agent_monitor, daily_report, performance_tracker
from savyant_hq.orchestration import agent_registry, task_manager
from savyant_hq.utils import commit

MAX_REWORK_PER_DAY = 5


class SalesDirector(BaseAgent):
	role_key = "sales_director"
	task_type = "Monitoring"

	def monitor(self, use_ai=True) -> dict:
		perf = performance_tracker.update()
		metrics = daily_report.collect(self.run)
		signals = agent_monitor.quality_signals()
		narrative, task_name = {}, None
		if use_ai:
			try:
				task, result = self.execute(
					{"metrics": {k: v for k, v in metrics.items() if k != "distribution"} | {"distribution": metrics["distribution"]}, "quality_signals": signals},
					instructions="Review today's metrics and quality signals, then submit the morning brief narrative, findings and any rework requests.",
				)
				task_name = task.name
				narrative = result or {}
			except cost_manager.BudgetExceeded:
				narrative = {}
		if not narrative:
			narrative = self.rule_based_narrative(metrics, signals)
		self.queue_rework(narrative.get("rework_requests") or [])
		brief = daily_report.save_brief(metrics, narrative, self.run)
		commit()
		self.milestone(f"AI Sales Director updated the daily report ({brief.name}): {brief.headline}", task_name)
		self.email_brief(brief)
		return {"brief": brief.name, "performance_rows": len(perf), "findings": len(narrative.get("quality_findings") or [])}

	def rule_based_narrative(self, m, signals) -> dict:
		ov = m["overview"]
		actions = []
		if ov["pending_approval"]:
			actions.append(f"Review {ov['pending_approval']} draft(s) waiting for approval.")
		if signals["repeated_failures"]:
			actions.append("Check failing agents: " + ", ".join(f"{f['agent']} ({f['failed_tasks']} failed)" for f in signals["repeated_failures"]))
		if signals["budget_stopped_runs_today"]:
			actions.append("The daily AI budget was reached; consider raising it or lowering the run volume.")
		return {
			"headline": f"{ov['qualified_today']} of {ov['daily_target']} qualified leads today, {ov['pending_approval']} drafts waiting for approval",
			"executive_summary": "Generated without AI (budget reached or Agent 5 unavailable); numbers are exact.",
			"recommended_actions": actions,
			"quality_findings": [],
			"rework_requests": [],
		}

	def queue_rework(self, requests: list):
		done_today = frappe.db.count("HQ Agent Task", {"task_type": "Rework", "creation": [">=", today()]})
		for r in requests:
			if done_today >= MAX_REWORK_PER_DAY:
				break
			role = agent_registry.CODE_TO_ROLE.get(r.get("agent_code"))
			agent = agent_registry.agent_name(role) if role else None
			ref = (r.get("reference") or "").strip()
			if not agent or not ref:
				continue
			prospect = ref if ref.startswith("PROS-") and frappe.db.exists("HQ Prospect", ref) else None
			draft = ref if ref.startswith("DRAFT-") and frappe.db.exists("HQ Outreach Draft", ref) else None
			if not (prospect or draft):
				continue
			if task_manager.queue_rework(agent, r.get("reason"), requested_by=self.agent.name, prospect=prospect, draft=draft, run=self.run):
				done_today += 1
				self.milestone(f"AI Sales Director asked {agent} to redo {ref}: {(r.get('reason') or '')[:150]}")

	def email_brief(self, brief):
		"""Internal report to the configured team addresses (not prospect outreach)."""
		s = self.settings
		if not cint(s.brief_email_enabled):
			return
		recipients = [e.strip() for e in (s.brief_recipients or "").replace("\n", ",").split(",") if e.strip()]
		if not recipients:
			return
		frappe.sendmail(recipients=recipients, subject=f"Savyant HQ brief, {today()}: {brief.headline}", message=brief.content, reference_doctype="HQ Daily Brief", reference_name=brief.name)
		frappe.db.set_value("HQ Daily Brief", brief.name, "emailed", 1)
