# Copyright (c) 2026, Savyant Systems and contributors

import frappe
from frappe import _


def execute(filters=None):
	f = filters or {}
	conds, vals = ["p.qualification_status = 'Qualified'"], {}
	for key in ("region", "priority", "erp_category", "buying_signal_category", "industry_category"):
		if f.get(key):
			conds.append(f"p.{key} = %({key})s")
			vals[key] = f[key]
	if f.get("min_score"):
		conds.append("p.fit_score >= %(min_score)s")
		vals["min_score"] = f["min_score"]
	if not f.get("include_dnc"):
		conds.append("p.do_not_contact = 0")
	order = {"Lead Score": "p.fit_score desc", "Conversion Estimate": "p.conversion_probability desc", "Newest": "p.creation desc"}.get(f.get("sort_by"), "p.fit_score desc")
	data = frappe.db.sql(
		f"""select p.name as prospect, p.company_name, p.region, p.country, p.industry_category, p.fit_score, p.conversion_probability,
		p.priority, p.buying_signal, p.buying_signal_category, p.erp_category, p.current_erp, s.recommended_action, s.confidence_level,
		p.status, p.contact_name, p.contact_email
		from `tabHQ Prospect` p left join `tabHQ Lead Score` s on s.prospect = p.name and s.is_latest = 1
		where {' and '.join(conds)} order by {order} limit 1000""",
		vals,
		as_dict=True,
	)
	columns = [
		{"label": _("Prospect"), "fieldname": "prospect", "fieldtype": "Link", "options": "HQ Prospect", "width": 110},
		{"label": _("Company"), "fieldname": "company_name", "fieldtype": "Data", "width": 200},
		{"label": _("Region"), "fieldname": "region", "fieldtype": "Data", "width": 70},
		{"label": _("Lead Score"), "fieldname": "fit_score", "fieldtype": "Int", "width": 90},
		{"label": _("Conversion Estimate %"), "fieldname": "conversion_probability", "fieldtype": "Percent", "width": 110},
		{"label": _("Confidence"), "fieldname": "confidence_level", "fieldtype": "Data", "width": 85},
		{"label": _("Priority"), "fieldname": "priority", "fieldtype": "Data", "width": 90},
		{"label": _("Buying Intent"), "fieldname": "buying_signal", "fieldtype": "Data", "width": 220},
		{"label": _("Signal Category"), "fieldname": "buying_signal_category", "fieldtype": "Data", "width": 150},
		{"label": _("ERP Opportunity"), "fieldname": "erp_category", "fieldtype": "Data", "width": 190},
		{"label": _("Current ERP"), "fieldname": "current_erp", "fieldtype": "Data", "width": 110},
		{"label": _("Recommended Action"), "fieldname": "recommended_action", "fieldtype": "Data", "width": 260},
		{"label": _("Stage"), "fieldname": "status", "fieldtype": "Data", "width": 100},
		{"label": _("Contact"), "fieldname": "contact_name", "fieldtype": "Data", "width": 140},
	]
	return columns, data
