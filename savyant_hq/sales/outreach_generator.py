"""Creating, revising and routing outreach drafts. No function here sends anything.

Lifecycle: Draft (Agent 4: Pending Review) -> Agent 4 APPROVED or Manual Review -> Pending Approval
(+ HQ Human Approval) -> a person approves -> a person sends or marks as sent.
"""

import frappe
from frappe.utils import validate_email_address

from savyant_hq.utils import domain_of, root_domain

OPEN_STATUSES = ["Draft", "Pending Approval", "Approved"]


class DraftRefused(ValueError):
	pass


def _recipient(prospect, to_email=None):
	if to_email:
		return to_email.strip()
	if prospect.primary_contact:
		email = frappe.db.get_value("HQ Contact", prospect.primary_contact, "business_email")
		if email:
			return email
	return prospect.contact_email or prospect.business_email


def _check_sources(prospect, sources):
	"""Keep only URLs that are part of the prospect's recorded evidence (by domain)."""
	evidence = {root_domain(domain_of(e.source_url)) for e in prospect.evidence}
	kept, dropped = [], []
	for url in sources or []:
		(kept if root_domain(domain_of(url)) in evidence else dropped).append(url)
	return kept, dropped


def create_draft(prospect, outreach: dict, agent=None, draft_type="First Touch", channel="Email", to_email=None, reply=None) -> str:
	if prospect.do_not_contact:
		raise DraftRefused("Prospect is Do Not Contact")
	if frappe.db.exists("HQ Outreach Draft", {"prospect": prospect.name, "draft_type": draft_type, "status": ["in", OPEN_STATUSES]}):
		raise DraftRefused(f"A {draft_type} draft is already open for this prospect")
	body = (outreach.get("body") or "").strip()
	if not body:
		raise DraftRefused("Empty email body")
	if channel == "Email" and not (outreach.get("subject") or "").strip():
		raise DraftRefused("Email drafts need a subject")
	to = _recipient(prospect, to_email) if channel == "Email" else None
	if to and not validate_email_address(to):
		to = None
	kept, dropped = _check_sources(prospect, outreach.get("sources_used"))
	reason = outreach.get("personalization_reason") or ""
	if dropped:
		reason += f"\n[System] Sources not in recorded evidence were removed: {', '.join(dropped)[:500]}"
	doc = frappe.get_doc(
		{
			"doctype": "HQ Outreach Draft",
			"prospect": prospect.name,
			"contact": prospect.primary_contact,
			"channel": channel,
			"draft_type": draft_type,
			"to_email": to,
			"subject": (outreach.get("subject") or "")[:140],
			"body": body,
			"linkedin_message": (outreach.get("linkedin_message") or "")[:1900] or None,
			"personalization_reason": reason[:2000],
			"buying_signal_ref": (outreach.get("referenced_signal") or "")[:1000],
			"recommended_cta": (outreach.get("cta") or "")[:140],
			"sources_used": "\n".join(kept)[:2000],
			"status": "Draft",
			"agent3_status": "Generated",
			"agent4_status": "Pending Review",
			"revision_count": 0,
			"sequence_no": frappe.db.count("HQ Outreach Draft", {"prospect": prospect.name}) + 1,
			"reply": reply,
			"created_by_agent": agent,
		}
	).insert(ignore_permissions=True)
	if draft_type == "First Touch" and prospect.status in ("Qualified", "Scored"):
		frappe.db.set_value("HQ Prospect", prospect.name, "status", "Draft Ready")
	return doc.name


def revise_draft(draft_name, outreach: dict, changes: str = ""):
	d = frappe.get_doc("HQ Outreach Draft", draft_name)
	p = frappe.get_doc("HQ Prospect", d.prospect)
	kept, dropped = _check_sources(p, outreach.get("sources_used"))
	d.flags.agent_update = True
	d.subject = (outreach.get("subject") or d.subject or "")[:140]
	d.body = (outreach.get("body") or d.body or "").strip()
	d.linkedin_message = (outreach.get("linkedin_message") or d.linkedin_message or "")[:1900] or None
	d.personalization_reason = ((outreach.get("personalization_reason") or "") + (f"\n[Revision] {changes}" if changes else ""))[:2000]
	d.buying_signal_ref = (outreach.get("referenced_signal") or d.buying_signal_ref or "")[:1000]
	d.recommended_cta = (outreach.get("cta") or d.recommended_cta or "")[:140]
	d.sources_used = "\n".join(kept)[:2000]
	d.revision_count = (d.revision_count or 0) + 1
	d.agent3_status = "Revised"
	d.agent4_status = "Pending Review"
	d.status = "Draft"
	d.save(ignore_permissions=True)
	return d.name


def send_to_human(draft_name, manual_review=False, comment=None):
	d = frappe.get_doc("HQ Outreach Draft", draft_name)
	d.flags.agent_update = True
	d.status = "Pending Approval"
	d.agent4_status = "Manual Review" if manual_review else "Approved"
	d.save(ignore_permissions=True)
	if not frappe.db.exists("HQ Human Approval", {"outreach_draft": d.name, "approval_status": "Pending"}):
		frappe.get_doc(
			{
				"doctype": "HQ Human Approval",
				"outreach_draft": d.name,
				"prospect": d.prospect,
				"approval_status": "Pending",
				"manual_review": 1 if manual_review else 0,
				"approval_comments": comment,
			}
		).insert(ignore_permissions=True)


def reject_by_agent(draft_name, reason):
	d = frappe.get_doc("HQ Outreach Draft", draft_name)
	d.flags.agent_update = True
	d.status = "Rejected"
	d.agent4_status = "Rejected"
	d.reject_reason = (reason or "")[:2000]
	d.save(ignore_permissions=True)


def reject_open_drafts(prospect, reason):
	for name in frappe.get_all("HQ Outreach Draft", filters={"prospect": prospect, "status": ["in", ["Draft", "Pending Approval", "Approved"]]}, pluck="name"):
		d = frappe.get_doc("HQ Outreach Draft", name)
		d.flags.agent_update = True
		d.status = "Rejected"
		d.reject_reason = reason
		d.save(ignore_permissions=True)
		for a in frappe.get_all("HQ Human Approval", filters={"outreach_draft": name, "approval_status": "Pending"}, pluck="name"):
			frappe.db.set_value("HQ Human Approval", a, {"approval_status": "Rejected", "approval_comments": reason})

