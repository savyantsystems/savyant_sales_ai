"""Turns inbound emails from prospects into HQ Reply records."""

import frappe
from frappe.utils import now_datetime, parse_addr

from savyant_hq.utils import html_to_text, log_event


def on_communication(doc, method=None):
	try:
		_handle(doc)
	except Exception:
		frappe.log_error(title="Savyant HQ: reply capture failed")


def _handle(doc):
	if doc.communication_type != "Communication" or doc.sent_or_received != "Received":
		return
	if doc.communication_medium and doc.communication_medium != "Email":
		return

	email = (parse_addr(doc.sender or "")[1] or "").strip().lower()
	prospect = None
	if doc.reference_doctype == "HQ Prospect" and doc.reference_name:
		prospect = doc.reference_name
	elif email:
		prospect = frappe.db.get_value("HQ Prospect", {"contact_email": email}, "name")
		if not prospect:
			prospect = frappe.db.get_value("HQ Outreach Draft", {"to_email": email, "status": "Sent"}, "prospect")
	if not prospect or frappe.db.exists("HQ Reply", {"communication": doc.name}):
		return

	reply = frappe.get_doc(
		{
			"doctype": "HQ Reply",
			"prospect": prospect,
			"from_email": email,
			"received_on": doc.communication_date or now_datetime(),
			"communication": doc.name,
			"subject": (doc.subject or "")[:140],
			"content": html_to_text(doc.content)[:20000],
		}
	).insert(ignore_permissions=True)

	p = frappe.get_doc("HQ Prospect", prospect)
	if p.status in ("Contacted", "No Response", "Draft Ready", "Scored", "Qualified"):
		p.status = "Replied"
		p.save(ignore_permissions=True)

	log_event(step_type="Info", tool_name="inbound_reply", content=f"Reply {reply.name} from {email} for {prospect}")
	frappe.enqueue(
		"savyant_hq.orchestration.orchestrator.classify_reply_now",
		reply=reply.name,
		queue="default",
		enqueue_after_commit=True,
	)
