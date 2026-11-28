"""Install / migrate hooks: roles, default settings, the agents, the knowledge base and model prices."""

import json

import frappe

from savyant_hq.agents.prompts import AGENTS, DEFAULT_ICP, DEFAULT_PITCH, RETIRED_ROLE_KEYS
from savyant_hq.permissions import HQ_ROLES

SETTING_DEFAULTS = {
	"dry_run": 1,
	"run_at": "07:00:00",
	"daily_lead_target": 10,
	"leads_per_run": 12,
	"batch_size": 25,
	"advanced_model": "claude-opus-5-5",
	"default_model": "claude-sonnet-5-5",
	"fast_model": "claude-haiku-5-5",
	"enable_refusal_fallback": 1,
	"max_tokens": 16000,
	"max_iterations": 16,
	"retry_limit": 2,
	"daily_budget_usd": 10,
	"price_input_per_mtok": 4,
	"price_output_per_mtok": 20,
	"price_web_search_per_1k": 10,
	"search_provider": "Claude Web Search",
	"web_search_max_uses": 8,
	"sender_company": "Savyant Systems",
	"company_pitch": DEFAULT_PITCH,
	"icp_description": DEFAULT_ICP,
	"max_employee_count": 100,
	"target_industries": "Manufacturing, Trading, FMCG, Wholesale & Distribution, Warehousing & Logistics, Retail, Services",
	"region_india": 1,
	"region_uk": 1,
	"region_europe": 1,
	"region_uae": 1,
	"w_buying_intent": 25,
	"w_icp_fit": 20,
	"w_migration": 15,
	"w_size_growth": 10,
	"w_decision_maker": 10,
	"w_signal_strength": 10,
	"w_evidence": 10,
	"min_fit_score": 60,
	"hot_threshold": 80,
	"warm_threshold": 60,
	"low_threshold": 40,
	"outreach_tone": "Consultative",
	"review_threshold": 75,
	"max_revisions": 2,
	"uk_sic_codes": "25110,25620,28290,46690,46900",
	"followup_after_days": 4,
	"max_followups": 2,
	"outreach_footer": "If you'd rather not hear from us, just reply \"unsubscribe\" and we won't contact you again.",
	"brief_email_enabled": 1,
}

# First-party Anthropic API list prices (USD per million tokens). Administrators keep this table current.
MODEL_PRICES = [
	("claude-opus-5-5", 4.0, 20.0, 0.20),
	("claude-sonnet-5-5", 2.0, 10.0, 0.10),
	("claude-haiku-5-5", 0.10, 0.50, 0.01),
]

KNOWLEDGE = [
	("Company Information", "Savyant Systems - website", "Official website: https://savyantsystems.com", 1),
	("Company Information", "Savyant Systems - introduction", "Savyant Systems is a Frappe / ERPNext implementation partner that implements, migrates, customises and integrates ERPNext for growing businesses.", 1),
	(
		"Services",
		"Services offered",
		"ERPNext Implementation; Frappe Development; ERP Migration; ERP Customization; Business Process Consulting; "
		"Accounting; Inventory Management; Manufacturing; Supply Chain; HRMS; CRM; Third-party Integrations; API Development; "
		"Mobile Application Development; Web Application Development; AI Automation; Agentic AI Solutions.",
		1,
	),
	("Ready-Made Applications", "Ready-made applications", "Biometric Integration; Barcode Solutions.", 1),
	("Company Information", "Company profile (to complete)", "Administrator: add the company profile here, then tick Active.", 0),
	("Team & Certifications", "Team experience and certifications (to complete)", "Administrator: add verified team experience and certifications here, then tick Active.", 0),
	("Case Studies & References", "Case studies and references (to complete)", "Administrator: add case studies and client references you are allowed to mention, then tick Active.", 0),
]


def before_install():
	ensure_roles()


def after_install():
	ensure_roles()
	seed_settings()
	seed_agents()
	seed_knowledge()
	_crm_setup()
	frappe.db.commit()


def after_migrate():
	ensure_roles()
	seed_agents()
	seed_model_prices()
	_crm_setup()


def ensure_roles():
	for role in HQ_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def seed_settings(only_empty=True):
	s = frappe.get_single("HQ Settings")
	for field, value in SETTING_DEFAULTS.items():
		if not only_empty or s.get(field) in (None, "", 0):
			s.set(field, value)
	s.dry_run = 1  # always start safe
	s.flags.ignore_mandatory = True
	s.save(ignore_permissions=True)
	seed_model_prices()


def seed_model_prices():
	s = frappe.get_single("HQ Settings")
	if s.get("model_prices"):
		return
	for model, inp, out, cache in MODEL_PRICES:
		s.append("model_prices", {"model": model, "input_per_mtok": inp, "output_per_mtok": out, "cache_read_per_mtok": cache})
	s.flags.ignore_mandatory = True
	s.flags.ignore_validate = True
	s.save(ignore_permissions=True)


def seed_agents(reset=False):
	for d in AGENTS:
		name = frappe.db.get_value("HQ Agent", {"role_key": d["role_key"]}, "name")
		doc = frappe.get_doc("HQ Agent", name) if name else frappe.new_doc("HQ Agent")
		identity = {"agent_code": d["agent_code"], "agent_class": d["agent_class"], "agent_role": d["agent_role"], "sequence": d["sequence"]}
		if name and not reset:
			doc.update(identity)  # keep the administrator's prompt, tools and model settings
		else:
			if not name:
				doc.agent_name = d["agent_name"]
				doc.enabled = 1
			doc.update(
				{
					**identity,
					"role_key": d["role_key"],
					"agent_type": "LLM",
					"model_tier": d["model_tier"],
					"effort": d.get("effort"),
					"tools": d["tools"],
					"description": d["description"],
					"system_prompt": d["prompt"],
					"input_schema": json.dumps(d["input_schema"], indent=1) if d.get("input_schema") else None,
					"output_schema": json.dumps(d["output_schema"], indent=1) if d.get("output_schema") else None,
				}
			)
		doc.save(ignore_permissions=True)
	for name in frappe.get_all("HQ Agent", filters={"role_key": ["in", RETIRED_ROLE_KEYS]}, pluck="name"):
		frappe.db.set_value("HQ Agent", name, {"agent_class": "Retired", "enabled": 0})


def seed_knowledge():
	if frappe.db.count("HQ Knowledge Item"):
		return
	for i, (cat, title, content, active) in enumerate(KNOWLEDGE, 1):
		frappe.get_doc({"doctype": "HQ Knowledge Item", "category": cat, "title": title, "content": content, "active": active, "sequence": i}).insert(ignore_permissions=True)


def _crm_setup():
	from savyant_hq.integrations import erpnext_crm

	try:
		erpnext_crm.setup()
	except Exception:
		frappe.log_error(title="Savyant HQ: ERPNext CRM setup failed")


def reset_agents():
	"""bench --site <site> execute savyant_hq.install.reset_agents"""
	seed_agents(reset=True)
	frappe.db.commit()
