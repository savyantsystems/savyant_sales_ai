"""Small helpers shared by the engine, doctypes and API."""

import re
from urllib.parse import urlparse

import frappe
from frappe.utils import now_datetime

REALTIME_EVENT = "hq_agent_event"

# Second-level labels used under country TLDs (example.co.uk, example.co.in, example.com.au ...)
_SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu", "gen", "firm", "ind", "nic", "ltd", "plc", "me"}

_COMPANY_SUFFIXES = {
	"pvt", "private", "ltd", "limited", "llc", "plc", "llp", "gmbh", "ag", "bv", "nv", "sa", "sas", "sarl",
	"srl", "spa", "fze", "fzco", "fzllc", "fz", "dmcc", "inc", "corp", "corporation", "co", "company", "the",
	"group", "holdings", "international", "india", "uk", "est", "trading",
}


def domain_of(url: str | None) -> str:
	"""Hostname of a URL without www, lower-cased. Works for bare domains too."""
	if not url:
		return ""
	url = url.strip()
	if "://" not in url:
		url = "http://" + url
	try:
		host = (urlparse(url).hostname or "").lower()
	except ValueError:
		return ""
	return host[4:] if host.startswith("www.") else host


def root_domain(host_or_url: str | None) -> str:
	"""Registrable domain: news.bbc.co.uk -> bbc.co.uk, jobs.acme.com -> acme.com."""
	host = domain_of(host_or_url) if host_or_url and ("/" in host_or_url or ":" in host_or_url) else (host_or_url or "").lower()
	host = host[4:] if host.startswith("www.") else host
	parts = [p for p in host.split(".") if p]
	if len(parts) <= 2:
		return ".".join(parts)
	if len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL:
		return ".".join(parts[-3:])
	return ".".join(parts[-2:])


def normalize_company_name(name: str) -> str:
	name = (name or "").lower().replace("&", " and ")
	name = re.sub(r"[^a-z0-9 ]+", " ", name)
	words = [w for w in name.split() if w not in _COMPANY_SUFFIXES]
	return " ".join(words) or re.sub(r"\s+", " ", (name or "").strip())


def dedupe_key(company_name: str, country: str | None) -> str:
	return f"{normalize_company_name(company_name)}|{(country or '').strip().lower()}"[:180]


def html_to_text(html: str | None) -> str:
	if not html:
		return ""
	try:
		from bs4 import BeautifulSoup

		soup = BeautifulSoup(html, "html.parser")
		for tag in soup(["script", "style"]):
			tag.decompose()
		text = soup.get_text("\n")
	except Exception:
		text = re.sub(r"<[^>]+>", " ", html)
	return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def truncate(text, limit=20000) -> str:
	text = "" if text is None else str(text)
	return text if len(text) <= limit else text[:limit] + f"\n... [truncated {len(text) - limit} chars]"


def publish(data: dict):
	"""Broadcast a live event to the Agent Map page (all desk users of the site)."""
	try:
		frappe.publish_realtime(REALTIME_EVENT, data, after_commit=False)
	except Exception:
		pass


def log_event(run=None, task=None, agent=None, step_type="Info", tool_name=None, content="", tokens_in=0, tokens_out=0):
	"""Persist one step for the replay, and push it live to the Agent Map."""
	content = truncate(content)
	try:
		frappe.get_doc(
			{
				"doctype": "HQ Agent Log",
				"run": run,
				"task": task,
				"agent": agent,
				"step_type": step_type,
				"tool_name": tool_name,
				"content": content,
				"tokens_in": tokens_in or 0,
				"tokens_out": tokens_out or 0,
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep: make progress visible to the live map
	except Exception:
		frappe.log_error(title="Savyant HQ: could not write agent log")
	publish(
		{
			"type": "log",
			"run": run,
			"task": task,
			"agent": agent,
			"step_type": step_type,
			"tool_name": tool_name,
			"snippet": content[:280],
			"ts": str(now_datetime()),
		}
	)


def has_hq_role(user=None) -> bool:
	roles = set(frappe.get_roles(user))
	return bool(roles & {"HQ Approver", "System Manager"})
