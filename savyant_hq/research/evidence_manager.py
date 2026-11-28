"""Evidence rows on HQ Prospect. Independence is by registrable domain: two pages of one site count once."""

from frappe.utils import getdate, now_datetime

from savyant_hq.utils import domain_of, root_domain

SOURCE_TYPES = ["Registry", "Company Website", "News", "Job Posting", "Directory", "Social", "Search Result", "Other"]
VERIFIES = ["Existence", "Website", "Employee Count", "Buying Signal", "Current ERP", "Contact", "Business Activity", "Industry", "Other"]


def evidence_row(url, source_type, claim, agent, verifies="Other", published_on=None):
	if not url or not domain_of(url):
		raise ValueError(f"Evidence needs a full source URL, got {url!r}")
	row = {
		"source_url": url[:500],
		"source_type": source_type if source_type in SOURCE_TYPES else "Other",
		"verifies": verifies if verifies in VERIFIES else "Other",
		"claim": (claim or "")[:1000],
		"found_by": agent,
		"found_on": now_datetime(),
	}
	if published_on:
		try:
			row["published_on"] = getdate(published_on)
		except Exception:
			pass
	return row


def add_sources(prospect, sources, agent):
	"""Append new evidence rows (skips exact duplicates). Returns how many were added."""
	seen = {(e.source_url, e.claim or "") for e in prospect.evidence}
	added = 0
	for s in sources or []:
		url = (s.get("url") or "").strip()
		if not url or not domain_of(url):
			continue
		key = (url[:500], (s.get("claim") or s.get("verifies_detail") or "")[:1000])
		if key in seen:
			continue
		prospect.append(
			"evidence",
			evidence_row(url, s.get("source_type") or s.get("type"), key[1], agent, s.get("verifies") or "Other", s.get("published_on")),
		)
		seen.add(key)
		added += 1
	return added


def distinct_domains(prospect, verifies=None) -> list[str]:
	return sorted(
		{
			root_domain(domain_of(e.source_url))
			for e in prospect.evidence
			if e.source_url and (verifies is None or e.verifies in verifies)
		}
		- {""}
	)
