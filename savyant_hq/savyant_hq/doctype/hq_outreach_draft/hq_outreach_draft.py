# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

"""Outreach draft with a mandatory human approval step.

Status (Human Approval Status) changes only through the whitelisted methods below or the agents'
workflow code. Approving never sends anything; sending is a separate, explicit action by a person,
and is impossible while Dry Run is ON.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from savyant_hq import permissions
from savyant_hq.integrations import email_integration
from savyant_hq.utils import log_event

EDITABLE_STATUSES = ("Draft", "Pending Approval")
CONTENT_FIELDS = ("subject", "body", "to_email", "linkedin_message")


class HQOutreachDraft(Document):
	def validate(self):
		if self.is_new():
			if self.status not in EDITABLE_STATUSES:
				frappe.throw(_("New drafts must start as Draft or Pending Approval"))
			return
		before = self.get_doc_before_save()
		if not before or self.flags.agent_update or self.flags.status_change_allowed:
			return
		if before.status != self.status or before.agent4_status != self.agent4_status:
			frappe.throw(_("Use the Approve / Reject / Request Revision / Send buttons to change the status"))
		if any(before.get(f) != self.get(f) for f in CONTENT_FIELDS):
			if before.status not in EDITABLE_STATUSES:
				frappe.throw(_("A draft cannot be edited after it is {0}").format(before.status))
			permissions.require_editor()

	# -------------------------------------------------------------- helpers

	def _set(self, **values):
		self.flags.status_change_allowed = True
		self.update(values)
		self.save(ignore_permissions=True)

	def _approval(self, status, comment=None):
		name = frappe.db.get_value("HQ Human Approval", {"outreach_draft": self.name}, "name", order_by="creation desc")
		values = {"approval_status": status, "action_by": frappe.session.user}
		if status in ("Approved", "Sent"):
			values["approved_on"] = now_datetime()
		if status == "Rejected":
			values["rejected_on"] = now_datetime()
		if comment:
			values["approval_comments"] = comment
		if name:
			doc = frappe.get_doc("HQ Human Approval", name)
			doc.update(values)
			doc.save(ignore_permissions=True)
		else:
			frappe.get_doc({"doctype": "HQ Human Approval", "outreach_draft": self.name, "prospect": self.prospect, **values}).insert(ignore_permissions=True)

	# -------------------------------------------------------------- actions

	@frappe.whitelist()
	def approve(self, comment=None):
		permissions.require_approver()
		if self.status != "Pending Approval":
			frappe.throw(_("Only drafts that are Pending Approval can be approved"))
		if self.channel == "Email" and not self.to_email:
			frappe.throw(_("Set the To email address before approving"))
		if frappe.db.get_value("HQ Prospect", self.prospect, "do_not_contact"):
			frappe.throw(_("This prospect is marked Do Not Contact"))
		self._set(status="Approved", approved_by=frappe.session.user, approved_on=now_datetime())
		self._approval("Approved", comment)
		log_event(step_type="Milestone", content=f"{frappe.session.user} approved {self.name} for sending (nothing sent yet)")
		return self.status

	@frappe.whitelist()
	def reject(self, reason=None):
		permissions.require_approver()
		if self.status not in EDITABLE_STATUSES + ("Approved",):
			frappe.throw(_("This draft can no longer be rejected"))
		self._set(status="Rejected", reject_reason=reason)
		self._approval("Rejected", reason)
		return self.status

	@frappe.whitelist()
	def request_revision(self, feedback):
		permissions.require_approver()
		if self.status not in EDITABLE_STATUSES:
			frappe.throw(_("Only drafts that are not yet approved can be sent back for revision"))
		if not (feedback or "").strip():
			frappe.throw(_("Say what should change"))
		self._set(status="Draft", agent4_status="Revision Required", agent3_status="Revision Requested", human_feedback=feedback)
		self._approval("Revision Requested", feedback)
		frappe.enqueue("savyant_hq.orchestration.orchestrator.revise_and_review", draft=self.name, queue="long", timeout=1800, enqueue_after_commit=True)
		return self.status

	@frappe.whitelist()
	def send_email(self):
		"""A person sends an approved email. Blocked while Dry Run is ON."""
		permissions.require_approver()
		email_integration.check_sendable(self)
		sent_on = email_integration.send(self, frappe.session.user)
		self._set(status="Sent", sent_on=sent_on, sent_by=frappe.session.user, sent_method="Email via Savyant HQ")
		self._approval("Sent")
		mark_prospect_contacted(self.prospect)
		return self.status

	@frappe.whitelist()
	def mark_sent(self):
		"""Status update only: the person sent the message outside Savyant HQ (e.g. LinkedIn)."""
		permissions.require_approver()
		if self.status != "Approved":
			frappe.throw(_("Only approved drafts can be marked as sent"))
		if frappe.db.get_value("HQ Prospect", self.prospect, "do_not_contact"):
			frappe.throw(_("This prospect is marked Do Not Contact"))
		self._set(status="Sent", sent_on=now_datetime(), sent_by=frappe.session.user, sent_method="Marked as Sent Manually")
		self._approval("Sent")
		mark_prospect_contacted(self.prospect)
		return self.status


def mark_prospect_contacted(prospect):
	p = frappe.get_doc("HQ Prospect", prospect)
	if p.status in ("Qualified", "Scored", "Draft Ready", "Nurture"):
		p.status = "Contacted"
	p.last_contacted_on = now_datetime()
	p.save(ignore_permissions=True)
