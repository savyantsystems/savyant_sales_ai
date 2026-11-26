# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, escape_html, now_datetime

from savyant_hq.engine.utils import has_hq_role, log_event

EDITABLE_STATUSES = ("Draft", "Pending Approval")


class HQOutreachDraft(Document):
	def validate(self):
		if self.is_new():
			if self.status not in EDITABLE_STATUSES:
				frappe.throw(_("New drafts must start as Draft or Pending Approval"))
			return

		before = self.get_doc_before_save()
		if not before or self.flags.status_change_allowed:
			return
		if before.status != self.status:
			frappe.throw(_("Use the Approve / Reject buttons to change the status"))
		if before.status not in EDITABLE_STATUSES and (before.body != self.body or before.subject != self.subject or before.to_email != self.to_email):
			frappe.throw(_("A draft cannot be edited after it is {0}").format(before.status))

	def _require_approver(self):
		if not has_hq_role():
			frappe.throw(_("Only users with the HQ Approver role can do this"), frappe.PermissionError)

	def _set_status(self, status, **values):
		self.flags.status_change_allowed = True
		self.status = status
		self.update(values)
		self.save(ignore_permissions=True)

	@frappe.whitelist()
	def approve(self):
		self._require_approver()
		if self.status != "Pending Approval":
			frappe.throw(_("Only drafts that are Pending Approval can be approved"))
		if self.channel == "Email" and not self.to_email:
			frappe.throw(_("Set the To email address before approving"))
		if frappe.db.get_value("HQ Prospect", self.prospect, "do_not_contact"):
			frappe.throw(_("This prospect is marked Do Not Contact"))
		self._set_status("Approved", approved_by=frappe.session.user, approved_on=now_datetime())
		if self.channel == "Email":
			frappe.enqueue(
				"savyant_hq.savyant_hq.doctype.hq_outreach_draft.hq_outreach_draft.send_draft",
				name=self.name,
				enqueue_after_commit=True,
			)
		return self.status

	@frappe.whitelist()
	def reject(self, reason=None):
		self._require_approver()
		if self.status not in EDITABLE_STATUSES:
			frappe.throw(_("Only drafts that are Draft or Pending Approval can be rejected"))
		self._set_status("Rejected", reject_reason=reason)
		return self.status

	@frappe.whitelist()
	def send_now(self):
		"""Retry sending an approved email (e.g. after Dry Run was switched off)."""
		self._require_approver()
		if self.status != "Approved" or self.channel != "Email":
			frappe.throw(_("Only approved email drafts can be sent"))
		send_draft(self.name)
		self.reload()
		return self.status

	@frappe.whitelist()
	def mark_sent(self):
		"""For LinkedIn messages, which a person sends by hand."""
		self._require_approver()
		if self.status != "Approved":
			frappe.throw(_("Only approved drafts can be marked as sent"))
		self._set_status("Sent", sent_on=now_datetime())
		_mark_prospect_contacted(self.prospect)
		return self.status


def _mark_prospect_contacted(prospect):
	p = frappe.get_doc("HQ Prospect", prospect)
	if p.status in ("Verified", "Researched", "New"):
		p.status = "Contacted"
	p.last_contacted_on = now_datetime()
	p.save(ignore_permissions=True)


def _body_html(body, footer):
	html = "<p>" + escape_html(body or "").replace("\n\n", "</p><p>").replace("\n", "<br>") + "</p>"
	if footer:
		html += f'<p style="color:#888;font-size:12px">{escape_html(footer)}</p>'
	return html


def send_draft(name):
	doc = frappe.get_doc("HQ Outreach Draft", name)
	if doc.status != "Approved" or doc.channel != "Email":
		return

	prospect = frappe.get_doc("HQ Prospect", doc.prospect)
	if prospect.do_not_contact:
		doc._set_status("Rejected", reject_reason="Prospect is Do Not Contact")
		return

	settings = frappe.get_single("HQ Settings")
	if cint(settings.dry_run):
		doc.add_comment("Comment", _("Dry Run is ON in HQ Settings, so this email was not sent."))
		log_event(step_type="Info", tool_name="send_email", content=f"Dry run: {doc.name} approved but not sent")
		return

	sender = None
	if settings.email_account:
		sender = frappe.db.get_value("Email Account", settings.email_account, "email_id")

	frappe.sendmail(
		recipients=[doc.to_email],
		sender=sender,
		subject=doc.subject or _("Hello from {0}").format(settings.sender_company or ""),
		message=_body_html(doc.body, settings.outreach_footer),
		reference_doctype="HQ Prospect",
		reference_name=prospect.name,
	)
	doc._set_status("Sent", sent_on=now_datetime())
	_mark_prospect_contacted(prospect.name)
	log_event(step_type="Info", tool_name="send_email", content=f"Sent {doc.name} to {doc.to_email}")
