"""Optional ERPNext CRM integration: create or update one ERPNext Lead per fully qualified prospect.

If ERPNext is not installed, every function here is a no-op and Savyant HQ keeps working on its own.
"""

import frappe
from frappe.utils import cint, validate_email_address

LEAD_SOURCE = "Savyant HQ"
CUSTOM_FIELDS = {
	"Lead": [
		{"fieldname": "hq_section", "fieldtype": "Section Break", "label": "Savyant HQ", "insert_after": "utm_source", "collapsible": 1},
		{"fieldname": "hq_prospect", "fieldtype": "Data", "label": "HQ Prospect", "insert_after": "hq_section", "read_only": 1, "search_index": 1},
		{"fieldname": "hq_lead_score", "fieldtype": "Int", "label": "HQ Lead Score", "insert_after": "hq_prospect", "read_only": 1},
		{"fieldname": "hq_priority", "fieldtype": "Data", "label": "HQ Priority", "insert_after": "hq_lead_score", "read_only": 1},
		{"fieldname": "hq_col", "fieldtype": "Column Break", "insert_after": "hq_priority"},
		{"fieldname": "hq_buying_signal", "fieldtype": "Data", "label": "Buying Signal", "insert_after": "hq_col", "read_only": 1},
		{"fieldname": "hq_current_erp", "fieldtype": "Data", "label": "Current ERP", "insert_after": "hq_buying_signal", "read_only": 1},
	]
}


def available() -> bool:
	return "erpnext" in frappe.get_installed_apps() and bool(frappe.db.exists("DocType", "Lead"))


def setup():
	"""Custom fields on Lead and the 'Savyant HQ' lead source (install / migrate)."""
	if not available():
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(CUSTOM_FIELDS, ignore_validate=True)
	if frappe.db.exists("DocType", "UTM Source") and not frappe.db.exists("UTM Source", LEAD_SOURCE):
		src = frappe.new_doc("UTM Source")
		src.name = LEAD_SOURCE
		src.flags.name_set = True
		src.slug = "savyant-hq"
		src.description = "Leads created by the Savyant HQ AI sales department"
		src.insert(ignore_permissions=True)


def _employee_bucket(meta, count, estimate):
	field = meta.get_field("no_of_employees")
	if not field or not field.options:
		return None
	n = cint(count)
	if not n and estimate:
		import re

		nums = [int(x) for x in re.findall(r"\d+", estimate)]
		n = max(nums) if nums else 0
	if not n:
		return None
	for opt in [o for o in field.options.split("\n") if o]:
		lo_hi = opt.replace("+", "-100000").split("-")
		try:
			lo, hi = int(lo_hi[0]), int(lo_hi[1])
		except (ValueError, IndexError):
			continue
		if lo <= n <= hi:
			return opt
	return None


def find_existing(p) -> str | None:
	if p.erpnext_lead and frappe.db.exists("Lead", p.erpnext_lead):
		return p.erpnext_lead
	meta = frappe.get_meta("Lead")
	if meta.has_field("hq_prospect"):
		name = frappe.db.get_value("Lead", {"hq_prospect": p.name}, "name")
		if name:
			return name
	email = p.contact_email or p.business_email
	if email:
		name = frappe.db.get_value("Lead", {"email_id": email}, "name")
		if name:
			return name
	if p.website:
		name = frappe.db.get_value("Lead", {"company_name": p.company_name, "website": p.website}, "name")
		if name:
			return name
	return None


def sync_prospect(p) -> str | None:
	"""Create or update the ERPNext Lead for a qualified, scored prospect. Returns the Lead name."""
	if not available() or p.qualification_status != "Qualified" or not p.scored:
		return None
	meta = frappe.get_meta("Lead")
	existing = find_existing(p)
	lead = frappe.get_doc("Lead", existing) if existing else frappe.new_doc("Lead")
	email = p.contact_email or p.business_email
	values = {
		"company_name": p.company_name,
		"first_name": p.contact_name or p.company_name,
		"lead_name": p.contact_name or p.company_name,
		"job_title": p.contact_role,
		"email_id": email if email and validate_email_address(email) else None,
		"website": p.website,
		"city": p.city,
		"country": p.country if p.country and frappe.db.exists("Country", p.country) else None,
		"territory": p.country if p.country and frappe.db.exists("Territory", p.country) else None,
		"industry": p.industry if p.industry and frappe.db.exists("Industry Type", p.industry) else None,
		"no_of_employees": _employee_bucket(meta, p.employee_count, p.employee_estimate),
		"utm_source": LEAD_SOURCE if frappe.db.exists("UTM Source", LEAD_SOURCE) else None,
		"hq_prospect": p.name,
		"hq_lead_score": p.fit_score,
		"hq_priority": p.priority,
		"hq_buying_signal": p.buying_signal,
		"hq_current_erp": p.current_erp,
	}
	for field, value in values.items():
		if value not in (None, "") and meta.has_field(field):
			lead.set(field, value)
	lead.flags.ignore_mandatory = True
	lead.save(ignore_permissions=True)
	if not existing:
		lead.add_comment("Comment", f"Created by Savyant HQ from {p.name}.\nScore {p.fit_score} ({p.priority}). Signal: {p.buying_signal or '-'}\n\n{(p.research_summary or '')[:3000]}")
	frappe.db.set_value("HQ Prospect", p.name, "erpnext_lead", lead.name)
	return lead.name
