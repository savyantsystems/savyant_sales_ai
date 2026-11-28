"""UK Companies House API (official registry). Needs a free API key in HQ Settings."""

import frappe
import requests


def _settings():
	return frappe.get_cached_doc("HQ Settings")

CH_API = "https://api.company-information.service.gov.uk"
CH_WEB = "https://find-and-update.company-information.service.gov.uk/company/"


def _ch_get(path, params=None):
	key = _settings().get_password("companies_house_api_key", raise_exception=False)
	if not key:
		raise ValueError("Companies House API key is not set in HQ Settings")
	resp = requests.get(CH_API + path, params=params, auth=(key, ""), timeout=30)
	if resp.status_code == 404:
		return None
	resp.raise_for_status()
	return resp.json()


def _addr(a):
	if not a:
		return ""
	keys = ("address_line_1", "address_line_2", "locality", "region", "postal_code", "country")
	return ", ".join(a.get(k) for k in keys if a.get(k))


def ch_search(query=None, sic_codes=None, location=None, incorporated_from=None, limit=20):
	limit = max(1, min(int(limit or 20), 50))
	if sic_codes or location or incorporated_from:
		params = {"company_status": "active", "size": limit}
		if query:
			params["company_name_includes"] = query
		if sic_codes:
			params["sic_codes"] = sic_codes
		if location:
			params["location"] = location
		if incorporated_from:
			params["incorporated_from"] = incorporated_from
		data = _ch_get("/advanced-search/companies", params) or {}
		return [
			{
				"company_name": i.get("company_name"),
				"company_number": i.get("company_number"),
				"status": i.get("company_status"),
				"incorporated": i.get("date_of_creation"),
				"sic_codes": i.get("sic_codes"),
				"address": _addr(i.get("registered_office_address")),
				"registry_url": CH_WEB + str(i.get("company_number")),
			}
			for i in data.get("items", [])
		]
	if not query:
		raise ValueError("Give a query, or sic_codes / location")
	data = _ch_get("/search/companies", {"q": query, "items_per_page": limit}) or {}
	return [
		{
			"company_name": i.get("title"),
			"company_number": i.get("company_number"),
			"status": i.get("company_status"),
			"incorporated": i.get("date_of_creation"),
			"address": i.get("address_snippet"),
			"registry_url": CH_WEB + str(i.get("company_number")),
		}
		for i in data.get("items", [])
	]


def ch_profile(company_number):
	number = str(company_number).strip().upper()
	profile = _ch_get(f"/company/{number}")
	if not profile:
		return {"error": f"Company {number} not found"}
	officers = _ch_get(f"/company/{number}/officers", {"items_per_page": 35}) or {}
	active = [
		{"name": o.get("name"), "role": o.get("officer_role"), "appointed_on": o.get("appointed_on"), "occupation": o.get("occupation")}
		for o in officers.get("items", [])
		if not o.get("resigned_on")
	][:15]
	accounts = profile.get("accounts", {}) or {}
	return {
		"company_name": profile.get("company_name"),
		"company_number": number,
		"status": profile.get("company_status"),
		"type": profile.get("type"),
		"incorporated": profile.get("date_of_creation"),
		"sic_codes": profile.get("sic_codes"),
		"registered_address": _addr(profile.get("registered_office_address")),
		"last_accounts_made_up_to": (accounts.get("last_accounts") or {}).get("made_up_to"),
		"accounts_type": (accounts.get("last_accounts") or {}).get("type"),
		"active_officers": active,
		"registry_url": CH_WEB + number,
	}
