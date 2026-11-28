"""OpenCorporates API: official registries for India, Europe, UAE and more."""

import frappe
import requests


def _settings():
	return frappe.get_cached_doc("HQ Settings")

OC_API = "https://api.opencorporates.com/v0.4/companies/search"


def oc_search(query, jurisdiction_code=None, limit=10):
	params = {"q": query, "per_page": max(1, min(int(limit or 10), 30)), "inactive": "false"}
	if jurisdiction_code:
		params["jurisdiction_code"] = jurisdiction_code.lower()
	token = _settings().get_password("opencorporates_api_token", raise_exception=False)
	if token:
		params["api_token"] = token
	resp = requests.get(OC_API, params=params, timeout=30)
	if resp.status_code in (401, 403):
		raise ValueError("OpenCorporates refused the request: set a valid API token in HQ Settings")
	resp.raise_for_status()
	companies = ((resp.json() or {}).get("results") or {}).get("companies") or []
	out = []
	for item in companies:
		c = item.get("company") or {}
		out.append(
			{
				"company_name": c.get("name"),
				"company_number": c.get("company_number"),
				"jurisdiction": c.get("jurisdiction_code"),
				"status": c.get("current_status"),
				"incorporated": c.get("incorporation_date"),
				"address": c.get("registered_address_in_full"),
				"registry_url": c.get("opencorporates_url"),
			}
		)
	return out
