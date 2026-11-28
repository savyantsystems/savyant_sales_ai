"""Applies Agent 2's verdict under the mandatory qualification rules.

Claude proposes; this module decides. A QUALIFIED verdict is downgraded when the evidence does not hold
up (two independent domains, official website, buying-signal evidence, region, size), and every email is
re-checked on its source page: emails that are not printed there are dropped, never guessed.
"""

import re

import frappe
from frappe.utils import cint, now_datetime

from savyant_hq.research import evidence_manager, website_research
from savyant_hq.sales import duplicate_detection
from savyant_hq.utils import domain_of

REGION_FIELDS = {"India": "region_india", "UK": "region_uk", "Europe": "region_europe", "UAE": "region_uae"}
MIN_DOMAINS = 2


def enabled_regions(settings):
	return [r for r, f in REGION_FIELDS.items() if cint(settings.get(f))]


def _upper_bound(estimate: str | None) -> int | None:
	nums = [int(n) for n in re.findall(r"\d+", (estimate or "").replace(",", ""))]
	return max(nums) if nums else None


def _lower_bound(estimate: str | None) -> int | None:
	nums = [int(n) for n in re.findall(r"\d+", (estimate or "").replace(",", ""))]
	return min(nums) if nums else None


def apply(prospect, result: dict, settings, agent: str, email_checker=None) -> dict:
	"""Save Agent 2's research on the prospect and set the final qualification. Returns a summary dict."""
	email_checker = email_checker or website_research.email_on_page
	p = prospect
	notes = []
	max_emp = cint(settings.max_employee_count) or 100

	# --- facts
	if result.get("official_website"):
		p.website = result["official_website"][:500]
	for field in ("registration_number", "industry", "industry_category", "erp_category", "employee_estimate", "employee_count_type", "company_status"):
		if result.get(field):
			p.set(field, result[field])
	if result.get("employee_count") is not None:
		p.employee_count = cint(result["employee_count"])
	if result.get("employee_evidence_url"):
		p.employee_evidence = result["employee_evidence_url"][:500]
	erp = (result.get("current_erp") or "").strip()
	if erp and erp.lower() != "unknown" and result.get("current_erp_evidence_url"):
		p.current_erp = erp[:140]
	elif erp and erp.lower() != "unknown":
		notes.append(f"Current ERP '{erp}' was not saved: no source URL given.")
	evidence_manager.add_sources(p, result.get("verification_sources"), agent)

	# --- company business email (only when printed on its source page)
	be, be_src = (result.get("business_email") or "").strip(), (result.get("business_email_source_url") or "").strip()
	if be:
		ok, why = email_checker(be, be_src) if frappe.utils.validate_email_address(be) else (False, "invalid email")
		if ok:
			p.business_email, p.business_email_source = be, be_src[:500]
		else:
			notes.append(f"Business email {be} discarded ({why}).")

	# --- contacts
	contacts = save_contacts(p, result.get("contacts") or [], email_checker, notes)

	# --- rules
	verdict = result.get("qualification") or "NEEDS MORE INFORMATION"
	reasons = []
	domains = evidence_manager.distinct_domains(p)
	region_ok = p.region in enabled_regions(settings)
	signal_domains = evidence_manager.distinct_domains(p, verifies={"Buying Signal"})

	if p.company_status in ("Inactive", "Dissolved"):
		verdict = "REJECTED"
		reasons.append(f"Company status is {p.company_status}.")
	if not region_ok:
		verdict = "REJECTED"
		reasons.append(f"Region {p.region or '-'} is not enabled.")

	size_known = p.employee_count_type in ("Exact", "Estimated")
	if p.employee_count_type == "Exact" and p.employee_count and p.employee_count > max_emp:
		verdict = "REJECTED"
		reasons.append(f"{p.employee_count} employees is above the {max_emp} target.")
	elif p.employee_count_type == "Estimated" and (_lower_bound(p.employee_estimate) or 0) > max_emp:
		verdict = "REJECTED"
		reasons.append(f"Estimated {p.employee_estimate} employees is above the {max_emp} target.")

	if verdict == "QUALIFIED":
		if len(domains) < MIN_DOMAINS:
			verdict = "NEEDS MORE INFORMATION"
			reasons.append(f"Only {len(domains)} independent source domain(s) ({', '.join(domains) or 'none'}); two are required.")
		if not p.website or not domain_of(p.website):
			verdict = "NEEDS MORE INFORMATION"
			reasons.append("No official website.")
		if not result.get("buying_signal_confirmed") or not signal_domains:
			verdict = "NEEDS MORE INFORMATION"
			reasons.append("Buying signal is not supported by recorded evidence.")
		if not size_known:
			verdict = "NEEDS MORE INFORMATION"
			reasons.append("Employee size could not be established; flagged for manual review.")
			p.needs_manual_review = 1
		elif p.employee_count_type == "Estimated" and (_upper_bound(p.employee_estimate) or 0) > max_emp:
			p.needs_manual_review = 1
			reasons.append(f"Estimated range {p.employee_estimate} crosses the {max_emp} target; flagged for manual review.")

	dup = duplicate_detection.find_duplicate(p.company_name, p.country, p.website, exclude=p.name)
	if dup:
		verdict = "REJECTED"
		p.duplicate_of = dup
		reasons.append(f"Duplicate of {dup}.")

	status_map = {"QUALIFIED": ("Qualified", "Qualified"), "REJECTED": ("Rejected", "Rejected"), "NEEDS MORE INFORMATION": ("Needs More Information", "Needs More Information")}
	p.qualification_status, p.status = status_map[verdict]
	p.verified = 1 if verdict == "QUALIFIED" else 0
	primary_email = next((c.business_email for c in contacts if c.business_email), None)
	p.outreach_ready = 1 if verdict == "QUALIFIED" and (primary_email or p.business_email) and not p.do_not_contact else 0

	missing = result.get("missing_information") or []
	criteria = "\n".join(f"- {c.get('criterion')}: {c.get('result')} ({c.get('note', '')})" for c in result.get("criteria") or [])
	p.qualification_note = "\n".join(
		filter(
			None,
			[
				f"Agent 2 verdict: {result.get('qualification')}. Final: {verdict}.",
				result.get("reasons"),
				"System checks: " + " ".join(reasons) if reasons else "",
				"Criteria:\n" + criteria if criteria else "",
				"Missing: " + "; ".join(missing) if missing else "",
				"Notes: " + " ".join(notes) if notes else "",
			],
		)
	)[:8000]
	p.save(ignore_permissions=True)

	intel = result.get("intelligence") or {}
	if intel:
		save_intelligence(p.name, intel | {"verification_sources": "\n".join(f"{s.get('url')} - {s.get('verifies')}: {s.get('claim')}" for s in result.get("verification_sources") or [])})
	return {"verdict": verdict, "model_verdict": result.get("qualification"), "reasons": reasons, "domains": domains, "contacts": len(contacts)}


def save_contacts(p, contacts: list, email_checker, notes: list):
	saved = []
	for c in contacts[:6]:
		name = (c.get("name") or "").strip()
		if not name or not c.get("source_url"):
			continue
		existing = frappe.db.get_value("HQ Contact", {"prospect": p.name, "contact_name": name}, "name")
		doc = frappe.get_doc("HQ Contact", existing) if existing else frappe.new_doc("HQ Contact")
		doc.update(
			{
				"prospect": p.name,
				"contact_name": name[:140],
				"designation": (c.get("designation") or "")[:140],
				"department": (c.get("department") or "")[:140],
				"decision_maker_relevance": c.get("relevance") if c.get("relevance") in ("High", "Medium", "Low") else "Medium",
				"public_profile_url": (c.get("public_profile_url") or "")[:500],
				"source_url": c["source_url"][:500],
				"contact_verification_status": "Verified on Source Page" if domain_of(c["source_url"]) else "Unverified",
			}
		)
		email = (c.get("email") or "").strip()
		if email:
			src = (c.get("email_source_url") or c["source_url"]).strip()
			ok, why = email_checker(email, src) if frappe.utils.validate_email_address(email) else (False, "invalid email")
			if ok:
				doc.business_email, doc.email_source_url, doc.email_verification_status = email, src[:500], "Verified on Source Page"
			else:
				doc.business_email, doc.email_source_url, doc.email_verification_status = None, src[:500], "Rejected - Not on Source Page"
				notes.append(f"Email for {name} discarded ({why}).")
		doc.save(ignore_permissions=True)
		saved.append(doc)

	if saved:
		rank = {"High": 0, "Medium": 1, "Low": 2}
		primary = sorted(saved, key=lambda d: (0 if d.business_email else 1, rank.get(d.decision_maker_relevance, 3)))[0]
		p.primary_contact = primary.name
		p.contact_name, p.contact_role = primary.contact_name, primary.designation
		p.contact_email = primary.business_email
		p.contact_linkedin = primary.public_profile_url
		p.contact_source = primary.source_url
	return saved


def save_intelligence(prospect, values: dict):
	name = frappe.db.get_value("HQ Company Intelligence", {"prospect": prospect}, "name")
	doc = frappe.get_doc("HQ Company Intelligence", name) if name else frappe.new_doc("HQ Company Intelligence")
	doc.prospect = prospect
	meta = frappe.get_meta("HQ Company Intelligence")
	for k, v in values.items():
		if v and meta.has_field(k):
			doc.set(k, str(v)[:20000])
	doc.last_research_date = now_datetime()
	doc.save(ignore_permissions=True)
	return doc.name
