"""Install / migrate hooks: role, default settings and the 11 agents."""

import frappe

from savyant_hq.engine.prompts import AGENTS, DEFAULT_ICP, DEFAULT_PITCH

SETTING_DEFAULTS = {
	"dry_run": 1,
	"run_at": "07:00:00",
	"default_model": "claude-sonnet-5-5",
	"fast_model": "claude-haiku-5-5",
	"max_tokens": 4096,
	"max_iterations": 14,
	"enable_web_search": 1,
	"web_search_max_uses": 5,
	"daily_budget_usd": 10,
	"price_input_per_mtok": 3,
	"price_output_per_mtok": 15,
	"price_web_search_per_1k": 10,
	"sender_company": "Savyant Systems",
	"company_pitch": DEFAULT_PITCH,
	"icp_description": DEFAULT_ICP,
	"region_india": 1,
	"region_uk": 1,
	"region_europe": 1,
	"region_uae": 1,
	"leads_per_run": 20,
	"batch_size": 15,
	"min_fit_score": 60,
	"uk_sic_codes": "25110,25620,28290,46690,46900",
	"followup_after_days": 4,
	"max_followups": 2,
	"outreach_footer": "If you'd rather not hear from us, just reply \"unsubscribe\" and we won't contact you again.",
	"brief_email_enabled": 1,
}


def before_install():
	# The role must exist before DocType permissions that reference it are synced.
	ensure_role()


def after_install():
	ensure_role()
	seed_settings()
	seed_agents()
	frappe.db.commit()


def after_migrate():
	ensure_role()
	seed_agents()


def ensure_role():
	if not frappe.db.exists("Role", "HQ Approver"):
		frappe.get_doc({"doctype": "Role", "role_name": "HQ Approver", "desk_access": 1}).insert(ignore_permissions=True)


def seed_settings():
	s = frappe.get_single("HQ Settings")
	# Runs only on first install, so empty / zero values are simply unset.
	for field, value in SETTING_DEFAULTS.items():
		if s.get(field) in (None, "", 0):
			s.set(field, value)
	s.dry_run = 1  # always start safe: nothing is emailed until a person turns this off
	s.flags.ignore_mandatory = True
	s.save(ignore_permissions=True)


def seed_agents(reset=False):
	for d in AGENTS:
		name = frappe.db.get_value("HQ Agent", {"role_key": d["role_key"]}, "name")
		if name and not reset:
			continue
		doc = frappe.get_doc("HQ Agent", name) if name else frappe.new_doc("HQ Agent")
		if not name:
			doc.agent_name = d["agent_name"]
			doc.enabled = 1
		doc.update(
			{
				"role_key": d["role_key"],
				"agent_type": d["agent_type"],
				"sequence": d["sequence"],
				"model_tier": d["model_tier"],
				"tools": d["tools"],
				"description": d["description"],
				"system_prompt": d["prompt"],
			}
		)
		doc.save(ignore_permissions=True)


def reset_agents():
	"""bench --site <site> execute savyant_hq.install.reset_agents"""
	seed_agents(reset=True)
	frappe.db.commit()
