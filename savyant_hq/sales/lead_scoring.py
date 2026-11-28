"""The configurable 100-point lead score. Agent 3 proposes component scores; this module caps each at its
weight, adds them up and sets the priority band, so the total always matches the configured model."""

import frappe
from frappe.utils import cint

COMPONENTS = [
	# (key in Agent 3 output, HQ Settings weight field, HQ Lead Score field, label)
	("buying_intent", "w_buying_intent", "buying_intent_score", "Actual ERP Buying Intent"),
	("icp_fit", "w_icp_fit", "icp_fit_score", "Business & ICP Fit"),
	("migration_opportunity", "w_migration", "migration_opportunity_score", "ERP Migration Opportunity"),
	("size_growth", "w_size_growth", "company_growth_score", "Company Size & Growth"),
	("decision_maker", "w_decision_maker", "decision_maker_score", "Decision-Maker Availability"),
	("signal_strength", "w_signal_strength", "signal_strength_score", "Buying Signal Strength"),
	("evidence_quality", "w_evidence", "evidence_quality_score", "Data & Evidence Quality"),
]
DEFAULT_WEIGHTS = {"w_buying_intent": 25, "w_icp_fit": 20, "w_migration": 15, "w_size_growth": 10, "w_decision_maker": 10, "w_signal_strength": 10, "w_evidence": 10}


def weights(settings) -> dict:
	w = {f: cint(settings.get(f)) if settings.get(f) is not None else d for f, d in DEFAULT_WEIGHTS.items()}
	return w if sum(w.values()) == 100 else dict(DEFAULT_WEIGHTS)


def weights_text(settings) -> str:
	w = weights(settings)
	return "\n".join(f"- {label}: up to {w[wf]} points (key: {key})" for key, wf, _, label in COMPONENTS)


def priority(total: int, settings) -> str:
	hot, warm, low = cint(settings.hot_threshold) or 80, cint(settings.warm_threshold) or 60, cint(settings.low_threshold) or 40
	if total >= hot:
		return "HOT"
	if total >= warm:
		return "WARM"
	if total >= low:
		return "LOW PRIORITY"
	return "REJECT / NURTURE"


def compute(scores: dict, settings) -> tuple[dict, int]:
	w = weights(settings)
	out = {}
	for key, wf, field, _ in COMPONENTS:
		raw = cint((scores.get(key) or {}).get("score"))
		out[field] = max(0, min(w[wf], raw))
	return out, sum(out.values())


def save(prospect, result: dict, settings, run=None) -> dict:
	components, total = compute(result.get("scores") or {}, settings)
	prio = priority(total, settings)
	conv = result.get("conversion") or {}
	prob = max(0, min(100, cint(conv.get("probability_percent"))))
	explanation = "\n".join(
		f"{label}: {components[field]}/{weights(settings)[wf]} - {(result['scores'].get(key) or {}).get('explanation', '')}"
		for key, wf, field, label in COMPONENTS
	)
	frappe.db.set_value("HQ Lead Score", {"prospect": prospect.name, "is_latest": 1}, "is_latest", 0)
	doc = frappe.get_doc(
		{
			"doctype": "HQ Lead Score",
			"prospect": prospect.name,
			"run": run,
			"is_latest": 1,
			"total_score": total,
			"priority": prio,
			"conversion_probability": prob,
			"confidence_level": conv.get("confidence") if conv.get("confidence") in ("Low", "Medium", "High") else "Low",
			"scoring_explanation": explanation,
			"conversion_reasons": conv.get("reasons"),
			"major_risks": conv.get("risks"),
			"missing_information": conv.get("missing_information"),
			"recommended_action": (result.get("recommended_action") or "")[:1000],
			**components,
		}
	).insert(ignore_permissions=True)

	prospect.fit_score = total
	prospect.priority = prio
	prospect.conversion_probability = prob
	prospect.scored = 1
	prospect.score_reason = f"{total}/100 ({prio}). {(result.get('recommended_action') or '')[:400]}"
	prospect.status = "Scored"
	prospect.save(ignore_permissions=True)
	return {"lead_score": doc.name, "total": total, "priority": prio, "conversion_probability": prob}


def eligible_for_outreach(prospect, settings) -> bool:
	return (
		prospect.qualification_status == "Qualified"
		and not prospect.do_not_contact
		and cint(prospect.fit_score) >= (cint(settings.min_fit_score) or 60)
		and prospect.priority in ("HOT", "WARM")
	)
