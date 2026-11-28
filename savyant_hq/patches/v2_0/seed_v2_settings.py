"""v2: fill the new HQ Settings fields with defaults (only fields that are still empty), seed the knowledge base."""

import frappe


def execute():
	from savyant_hq.install import SETTING_DEFAULTS, seed_knowledge, seed_model_prices

	s = frappe.get_single("HQ Settings")
	new_fields = [
		"daily_lead_target", "advanced_model", "enable_refusal_fallback", "retry_limit", "search_provider", "max_employee_count",
		"target_industries", "w_buying_intent", "w_icp_fit", "w_migration", "w_size_growth", "w_decision_maker", "w_signal_strength",
		"w_evidence", "hot_threshold", "warm_threshold", "low_threshold", "outreach_tone", "review_threshold", "max_revisions",
	]
	for f in new_fields:
		if s.get(f) in (None, "", 0):
			s.set(f, SETTING_DEFAULTS[f])
	if (s.max_tokens or 0) < 16000:
		s.max_tokens = SETTING_DEFAULTS["max_tokens"]
	s.dry_run = 1
	s.flags.ignore_mandatory = True
	s.save(ignore_permissions=True)
	seed_model_prices()
	seed_knowledge()
	for i, name in enumerate(frappe.get_all("HQ Agent", filters={"agent_class": "Retired"}, pluck="name", order_by="sequence"), 90):
		frappe.db.set_value("HQ Agent", name, "sequence", i)
