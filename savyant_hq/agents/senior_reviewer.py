"""Agent 4 - Senior Sales Reviewer: independent review of every draft before a person sees it."""

import frappe
from frappe.utils import cint

from savyant_hq.agents.base import BaseAgent
from savyant_hq.sales import outreach_generator
from savyant_hq.utils import commit

MAX = {"research_accuracy": 25, "personalization": 20, "business_relevance": 20, "professional_communication": 15, "value_proposition": 10, "cta_quality": 10}


def decide(result: dict, threshold: int) -> tuple[str, int, list, dict]:
	"""Final review result. The model's verdict can be made stricter here, never looser."""
	scores = {k: max(0, min(m, cint((result.get("scores") or {}).get(k)))) for k, m in MAX.items()}
	total = sum(scores.values())
	notes = []
	critical = [i for i in result.get("issues") or [] if i.get("severity") == "critical"]
	verdict = result.get("result") or "REVISION REQUIRED"
	if verdict == "APPROVED":
		if total < threshold:
			verdict = "REVISION REQUIRED"
			notes.append(f"Score {total} is below the approval threshold {threshold}.")
		if result.get("unsupported_claims") or result.get("factual_errors"):
			verdict = "REVISION REQUIRED"
			notes.append("Unsupported claims or factual errors must be fixed before approval.")
		if critical or result.get("compliance_risk"):
			verdict = "REVISION REQUIRED"
			notes.append("Critical or compliance issues found.")
	return verdict, total, notes, scores


class SeniorReviewer(BaseAgent):
	role_key = "senior_reviewer"
	task_type = "Review"

	def review(self, draft: str) -> dict:
		d = frappe.get_doc("HQ Outreach Draft", draft)
		if frappe.db.get_value("HQ Prospect", d.prospect, "do_not_contact"):
			outreach_generator.reject_by_agent(d.name, "Prospect is Do Not Contact")
			commit()
			return {"result": "REJECTED", "reason": "Do Not Contact"}
		task, result = self.execute(
			{"outreach_draft": d.name},
			instructions=f"Independently review outreach draft {d.name}. Start with get_draft_for_review.",
			prospect=d.prospect,
			draft=d.name,
		)
		if not result:
			return {"task": task.name, "result": None}

		threshold = cint(self.settings.review_threshold) or 75
		verdict, total, notes, scores = decide(result, threshold)
		issues = "\n".join(f"[{i.get('severity')}] {i.get('issue')}" for i in result.get("issues") or [])
		checklist = "\n".join(f"{'PASS' if c.get('passed') else 'FAIL'} - {c.get('item')}: {c.get('note', '')}" for c in result.get("checklist") or [])
		review = frappe.get_doc(
			{
				"doctype": "HQ Review",
				"outreach_draft": d.name,
				"prospect": d.prospect,
				"reviewer_agent": self.agent.name,
				"task": task.name,
				"revision_round": d.revision_count or 0,
				"review_result": verdict,
				"review_score": total,
				"compliance_risk": 1 if result.get("compliance_risk") else 0,
				"spam_risk": result.get("spam_risk") or "Low",
				"research_accuracy": scores["research_accuracy"],
				"personalization": scores["personalization"],
				"business_relevance": scores["business_relevance"],
				"professional_quality": scores["professional_communication"],
				"value_proposition": scores["value_proposition"],
				"cta_quality": scores["cta_quality"],
				"issues": "\n".join(filter(None, [issues, checklist])),
				"unsupported_claims": "\n".join((result.get("unsupported_claims") or []) + (result.get("factual_errors") or [])),
				"feedback": "\n".join(filter(None, [result.get("feedback"), " ".join(notes)])),
				"revision_instructions": result.get("revision_instructions"),
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("HQ Outreach Draft", d.name, "review_score", total)

		max_rev = cint(self.settings.max_revisions) if self.settings.max_revisions is not None else 2
		company = frappe.db.get_value("HQ Prospect", d.prospect, "company_name")
		if verdict == "APPROVED":
			outreach_generator.send_to_human(d.name)
			self.milestone(f"Senior Reviewer approved the draft for {company} ({total}/100); it is waiting for human approval", task.name)
		elif verdict == "REJECTED":
			outreach_generator.reject_by_agent(d.name, result.get("feedback") or "Rejected by Agent 4")
			self.milestone(f"Senior Reviewer rejected the draft for {company}: {(result.get('feedback') or '')[:150]}", task.name)
		elif (d.revision_count or 0) >= max_rev or d.draft_type != "First Touch":
			outreach_generator.send_to_human(d.name, manual_review=True, comment=f"Agent 4 asked for revision (score {total}) but the revision limit was reached; please review manually.")
			self.milestone(f"Senior Reviewer could not approve the draft for {company} within {max_rev} revisions; sent for manual review", task.name)
		else:
			d.reload()
			d.flags.agent_update = True
			d.agent4_status = "Revision Required"
			d.agent3_status = "Revision Requested"
			d.save(ignore_permissions=True)
			self.milestone(f"Senior Reviewer asked for a revision of the draft for {company} ({total}/100)", task.name)
		commit()
		return {"task": task.name, "review": review.name, "result": verdict, "score": total}
