"""Add approximate paid-tier Gemini prices so cost tracking and the budget work. Free-tier usage is not billed;
administrators should check current prices at ai.google.dev/pricing and edit the table."""

import frappe

PRICES = [("gemini-2.5-pro", 1.25, 10.0, 0.31), ("gemini-2.5-flash", 0.30, 2.50, 0.075), ("gemini-2.5-flash-lite", 0.10, 0.40, 0.025)]


def execute():
	s = frappe.get_single("HQ Settings")
	have = {r.model for r in s.get("model_prices") or []}
	for model, inp, out, cache in PRICES:
		if model not in have:
			s.append("model_prices", {"model": model, "input_per_mtok": inp, "output_per_mtok": out, "cache_read_per_mtok": cache})
	if not s.get("ai_provider"):
		s.ai_provider = "Anthropic Claude"
	for f, v in (("gemini_advanced_model", "gemini-2.5-flash"), ("gemini_model", "gemini-2.5-flash"), ("gemini_fast_model", "gemini-2.5-flash-lite")):
		if not s.get(f):
			s.set(f, v)
	s.flags.ignore_validate = True
	s.flags.ignore_mandatory = True
	s.save(ignore_permissions=True)
