"""Agent 2 - Lead Qualifier: independent KYC-style verification and the qualification verdict."""

import frappe

from savyant_hq.agents.base import BaseAgent
from savyant_hq.sales import qualification
from savyant_hq.utils import commit

MAX_FAILED_ATTEMPTS = 3


class LeadQualifier(BaseAgent):
	role_key = "lead_qualifier"
	task_type = "Qualification"

	def qualify(self, prospect: str, email_checker=None) -> dict:
		p = frappe.get_doc("HQ Prospect", prospect)
		if self.settings.get("simulation_mode") and email_checker is None:
			from savyant_hq.ai import simulator

			email_checker = simulator.email_on_page
		task, result = self.execute(
			{"prospect": p.name, "enabled_regions": qualification.enabled_regions(self.settings), "max_employees": self.settings.max_employee_count or 100},
			instructions=f"Verify and qualify prospect {p.name} ({p.company_name}). Start with get_prospect.",
			prospect=p.name,
		)
		if not result:
			failed = frappe.db.count("HQ Agent Task", {"prospect": p.name, "task_type": "Qualification", "status": "Failed"})
			if failed >= MAX_FAILED_ATTEMPTS:
				p.reload()
				p.qualification_status = p.status = "Needs More Information"
				p.needs_manual_review = 1
				p.qualification_note = f"Qualification failed {failed} times; needs manual review."
				p.save(ignore_permissions=True)
				commit()
			return {"task": task.name, "verdict": None}
		p.reload()
		outcome = qualification.apply(p, result, self.settings, self.agent.name, email_checker=email_checker)
		commit()
		word = {"QUALIFIED": "qualified", "REJECTED": "rejected", "NEEDS MORE INFORMATION": "needs more information on"}[outcome["verdict"]]
		extra = f" (Agent 2 said {outcome['model_verdict']}; {' '.join(outcome['reasons'])[:200]})" if outcome["verdict"] != outcome["model_verdict"] else ""
		self.milestone(f"Lead Qualifier {word} {p.company_name}{extra}", task.name)
		return {"task": task.name, **outcome}
