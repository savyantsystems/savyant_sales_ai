"""Agent 3 - VP of Sales: scoring, conversion estimate, sales intelligence report and personalised email."""

import frappe

from savyant_hq.agents import prompts
from savyant_hq.agents.base import BaseAgent
from savyant_hq.sales import lead_scoring, outreach_generator, qualification
from savyant_hq.utils import commit

REPORT_TO_INTEL = {
	"company_overview": "company_description",
	"business_model": "business_model",
	"current_erp": "erp_analysis",
	"erp_challenges": "business_challenges",
	"buying_signals": "buying_intent",
	"possible_requirements": "possible_requirements",
	"service_fit": "service_fit",
	"decision_maker_analysis": "decision_maker_analysis",
	"outreach_approach": "recommended_outreach",
	"next_action": "recommended_next_action",
}


class VPSales(BaseAgent):
	role_key = "vp_sales"
	task_type = "Scoring"

	def score(self, prospect: str) -> dict:
		p = frappe.get_doc("HQ Prospect", prospect)
		if p.do_not_contact:
			return {"skipped": "Do Not Contact"}
		task, result = self.execute(
			{"prospect": p.name, "mode": "score_and_draft"},
			instructions=f"Score prospect {p.name} ({p.company_name}), write the sales intelligence report and the first outreach email. Start with get_prospect.",
			prospect=p.name,
		)
		if not result:
			return {"task": task.name, "scored": False}
		p.reload()
		score = lead_scoring.save(p, result, self.settings, run=self.run)
		qualification.save_intelligence(p.name, {REPORT_TO_INTEL[k]: v for k, v in (result.get("report") or {}).items() if k in REPORT_TO_INTEL})
		out = {"task": task.name, "scored": True, **score, "draft": None}
		self.milestone(f"VP of Sales scored {p.company_name}: {score['total']}/100 ({score['priority']}), est. conversion {score['conversion_probability']}%", task.name)

		p.reload()
		if lead_scoring.eligible_for_outreach(p, self.settings) and result.get("outreach"):
			try:
				out["draft"] = outreach_generator.create_draft(p, result["outreach"], agent=self.agent.name)
				self.milestone(f"VP of Sales created an email draft for {p.company_name} ({out['draft']})", task.name)
			except outreach_generator.DraftRefused as e:
				out["draft_refused"] = str(e)
		elif not lead_scoring.eligible_for_outreach(p, self.settings):
			p.status = "Nurture"
			p.save(ignore_permissions=True)
		commit()
		return out

	def revise(self, draft: str) -> dict:
		d = frappe.get_doc("HQ Outreach Draft", draft)
		review = frappe.get_all(
			"HQ Review",
			filters={"outreach_draft": draft},
			fields=["feedback", "revision_instructions", "unsupported_claims", "issues"],
			order_by="creation desc",
			limit=1,
		)
		feedback = "\n".join(filter(None, [d.human_feedback and f"Approver: {d.human_feedback}"] + [f"{k}: {v}" for k, v in (review[0] if review else {}).items() if v]))
		task, result = self.execute(
			{"prospect": d.prospect, "mode": "revise_draft", "draft": f"Subject: {d.subject}\n\n{d.body}", "review_feedback": feedback or "Improve the draft."},
			instructions=f"Revise outreach draft {d.name} for prospect {d.prospect}. Fix every point in the review feedback.",
			prospect=d.prospect,
			draft=d.name,
			output_schema=prompts.VP_SALES_REVISION_OUTPUT,
			task_type="Draft Revision",
		)
		if not result:
			return {"task": task.name, "revised": False}
		outreach_generator.revise_draft(d.name, result["outreach"], result.get("changes_made") or "")
		frappe.db.set_value("HQ Outreach Draft", d.name, "human_feedback", None)
		commit()
		self.milestone(f"VP of Sales revised draft {d.name} ({result.get('changes_made', '')[:150]})", task.name)
		return {"task": task.name, "revised": True}
