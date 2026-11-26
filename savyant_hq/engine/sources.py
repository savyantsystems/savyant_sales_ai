"""External data sources: web pages, UK Companies House, OpenCorporates."""

import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse

import frappe
import requests

USER_AGENT = "Mozilla/5.0 (compatible; SavyantHQ/1.0; business research)"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")
_INTERESTING_LINK = re.compile(r"about|team|leadership|management|contact|career|job|news|press|media|investor", re.I)
MAX_BYTES = 2_000_000


def _settings():
	return frappe.get_cached_doc("HQ Settings")


# ------------------------------------------------------------------ web pages


def _check_public(url: str) -> str:
	"""Allow only public http(s) URLs (blocks localhost / internal network)."""
	parsed = urlparse(url if "://" in url else "https://" + url)
	if parsed.scheme not in ("http", "https") or not parsed.hostname:
		raise ValueError(f"Only http(s) URLs are allowed: {url}")
	try:
		infos = socket.getaddrinfo(parsed.hostname, None)
	except socket.gaierror as e:
		raise ValueError(f"Cannot resolve host {parsed.hostname}") from e
	for info in infos:
		ip = ipaddress.ip_address(info[4][0])
		if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
			raise ValueError(f"Blocked non-public address for {parsed.hostname}")
	return parsed.geturl()


def fetch_url(url: str, max_chars: int = 12000) -> dict:
	url = _check_public(url)
	session = requests.Session()
	resp = None
	for _ in range(6):  # follow redirects by hand so every hop is checked
		resp = session.get(
			url,
			headers={"User-Agent": USER_AGENT, "Accept-Language": "en"},
			timeout=20,
			allow_redirects=False,
			stream=True,
		)
		if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
			url = _check_public(urljoin(url, resp.headers.get("location", "")))
			resp.close()
			continue
		break
	else:
		raise ValueError("Too many redirects")

	ctype = resp.headers.get("content-type", "")
	if "html" not in ctype and "text" not in ctype:
		resp.close()
		return {"url": url, "status": resp.status_code, "error": f"Unsupported content type: {ctype or 'unknown'}"}

	raw = resp.raw.read(MAX_BYTES, decode_content=True)
	resp.close()
	html = raw.decode(resp.encoding or "utf-8", errors="ignore")

	from bs4 import BeautifulSoup

	soup = BeautifulSoup(html, "html.parser")
	title = soup.title.get_text(strip=True) if soup.title else ""
	emails = sorted({e for e in EMAIL_RE.findall(html) if not e.lower().endswith(_IMAGE_EXT)})[:30]

	links = []
	for a in soup.find_all("a", href=True):
		label = a.get_text(" ", strip=True)[:60]
		href = urljoin(url, a["href"])
		if _INTERESTING_LINK.search(label + " " + a["href"]) and href.startswith("http") and href not in [l["url"] for l in links]:
			links.append({"text": label, "url": href})
		if len(links) >= 25:
			break

	for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
		tag.decompose()
	text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
	return {
		"url": url,
		"status": resp.status_code,
		"title": title,
		"text": text[:max_chars],
		"truncated": len(text) > max_chars,
		"emails_on_page": emails,
		"useful_links": links,
	}


# ------------------------------------------------------------------ UK: Companies House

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


# ------------------------------------------------------------------ Global: OpenCorporates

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
