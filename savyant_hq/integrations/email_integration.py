"""Sending an approved email. Only ever called from a person's explicit "Send Email" action.

Never called by agents, the scheduler or the approval step. Dry Run blocks it completely.
"""

import frappe
from frappe import _
from frappe.utils import cint, escape_html, now_datetime

from savyant_hq.utils import log_event


def _body_html(body, footer):
	html = "<p>" + escape_html(body or "").replace("\n\n", "</p><p>").replace("\n", "<br>") + "</p>"
	if footer:
		html += f'<p style="color:#888;font-size:12px">{escape_html(footer)}</p>'
	return html


def check_sendable(doc):
	settings = frappe.get_single("HQ Settings")
	if cint(settings.dry_run):
		frappe.throw(_("Dry Run is ON in HQ Settings, so no email can be sent. Use Mark as Sent if you sent it yourself."))
	if doc.status != "Approved":
		frappe.throw(_("Only drafts approved by a person can be sent"))
	if doc.channel != "Email":
		frappe.throw(_("LinkedIn messages are sent by hand; use Mark as Sent"))
	if not doc.to_email:
		frappe.throw(_("Set the To email address first"))
	if frappe.db.get_value("HQ Prospect", doc.prospect, "do_not_contact"):
		frappe.throw(_("This prospect is marked Do Not Contact"))
	return settings


def send(doc, user):
	settings = check_sendable(doc)
	sender = frappe.db.get_value("Email Account", settings.email_account, "email_id") if settings.email_account else None
	frappe.sendmail(
		recipients=[doc.to_email],
		sender=sender,
		subject=doc.subject or _("Hello from {0}").format(settings.sender_company or ""),
		message=_body_html(doc.body, settings.outreach_footer),
		reference_doctype="HQ Prospect",
		reference_name=doc.prospect,
	)
	log_event(step_type="Info", tool_name="send_email", content=f"{user} sent {doc.name} to {doc.to_email}")
	return now_datetime()
