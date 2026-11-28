"""Small helpers shared across Savyant HQ: domains, dedupe keys, logging, realtime, commits."""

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


def commit():
	"""Commit so progress is visible live. Skipped inside tests so they can roll back."""
	if not frappe.flags.in_test:
		frappe.db.commit()  # nosemgrep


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


_SECRET_RE = re.compile(r"(sk-ant-[A-Za-z0-9_\-]{8,}|x-api-key['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,})")


def redact(text) -> str:
	"""Strip anything that looks like an API key before it reaches a log."""
	return _SECRET_RE.sub("[redacted]", "" if text is None else str(text))


def publish(data: dict):
	"""Broadcast a live event to the Agent Map, Office and Live Activity pages."""
	try:
		frappe.publish_realtime(REALTIME_EVENT, data, after_commit=False)
	except Exception:
		pass


def _next_seq(run):
	if not run:
		return 0
	return (frappe.db.sql("select coalesce(max(seq), 0) from `tabHQ Agent Log` where run=%s", (run,))[0][0] or 0) + 1


def log_event(
	run=None,
	task=None,
	agent=None,
	step_type="Info",
	tool_name=None,
	content="",
	tokens_in=0,
	tokens_out=0,
	duration_ms=None,
	error_details=None,
	input_snapshot=None,
	output_snapshot=None,
):
	"""Persist one step (for replay and audit) and push it live."""
	content = truncate(redact(content))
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
				"seq": _next_seq(run),
				"duration_ms": duration_ms,
				"error_details": truncate(redact(error_details)) if error_details else None,
				"input_snapshot": truncate(redact(input_snapshot), 8000) if input_snapshot else None,
				"output_snapshot": truncate(redact(output_snapshot), 8000) if output_snapshot else None,
			}
		).insert(ignore_permissions=True)
		commit()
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


def milestone(run, agent, message, task=None):
	"""A human-readable business event for the Live Activity feed, e.g. 'Lead Hunter discovered Acme Ltd'."""
	log_event(run, task, agent, "Milestone", content=message)
