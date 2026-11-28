"""Duplicate detection: one HQ Prospect per company (normalised name + country, or website domain)."""

import frappe

from savyant_hq.utils import dedupe_key, domain_of, root_domain


def find_duplicate(company_name, country=None, website=None, exclude=None) -> str | None:
	filters = {"dedupe_key": dedupe_key(company_name, country)}
	if exclude:
		filters["name"] = ["!=", exclude]
	existing = frappe.db.get_value("HQ Prospect", filters, "name")
	if existing:
		return existing
	domain = root_domain(domain_of(website)) if website else ""
	if domain:
		f = {"website_domain": domain}
		if exclude:
			f["name"] = ["!=", exclude]
		return frappe.db.get_value("HQ Prospect", f, "name")
	return None
