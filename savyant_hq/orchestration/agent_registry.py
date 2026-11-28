"""Which agent class handles which role, and lookups of the HQ Agent records."""

import importlib

import frappe

PRIMARY = {
	"lead_hunter": "savyant_hq.agents.lead_hunter.LeadHunter",
	"lead_qualifier": "savyant_hq.agents.lead_qualifier.LeadQualifier",
	"vp_sales": "savyant_hq.agents.vp_sales.VPSales",
	"senior_reviewer": "savyant_hq.agents.senior_reviewer.SeniorReviewer",
	"sales_director": "savyant_hq.agents.sales_director.SalesDirector",
}
AUXILIARY = {
	"followup_manager": "savyant_hq.agents.auxiliary.FollowupManager",
	"reply_classifier": "savyant_hq.agents.auxiliary.ReplyClassifier",
	"meeting_scheduler": "savyant_hq.agents.auxiliary.MeetingScheduler",
}
CODE_TO_ROLE = {"AGENT-1": "lead_hunter", "AGENT-2": "lead_qualifier", "AGENT-3": "vp_sales", "AGENT-4": "senior_reviewer", "AGENT-5": "sales_director"}


def agent_name(role_key, enabled_only=True) -> str | None:
	filters = {"role_key": role_key}
	if enabled_only:
		filters["enabled"] = 1
	return frappe.db.get_value("HQ Agent", filters, "name")


def agent_class(role_key):
	path = PRIMARY.get(role_key) or AUXILIARY.get(role_key)
	if not path:
		raise ValueError(f"No agent class for role {role_key}")
	module, cls = path.rsplit(".", 1)
	return getattr(importlib.import_module(module), cls)


def get(role_key, run=None):
	"""An agent instance for the role, or None if the HQ Agent is disabled / missing."""
	if not agent_name(role_key):
		return None
	return agent_class(role_key)(run=run)
