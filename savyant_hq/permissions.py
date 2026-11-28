"""Server-side role checks. Buttons in the UI are hidden too, but these are the checks that count."""

import frappe
from frappe import _

HQ_ADMIN = "HQ Administrator"
HQ_APPROVER = "HQ Approver"
HQ_SALES = "HQ Sales User"
HQ_VIEWER = "HQ Viewer"
HQ_ROLES = (HQ_ADMIN, HQ_APPROVER, HQ_SALES, HQ_VIEWER)

ADMIN_ROLES = {HQ_ADMIN, "System Manager"}
APPROVER_ROLES = ADMIN_ROLES | {HQ_APPROVER}
EDITOR_ROLES = APPROVER_ROLES | {HQ_SALES}
READER_ROLES = EDITOR_ROLES | {HQ_VIEWER}


def _roles(user=None):
	return set(frappe.get_roles(user))


def is_admin(user=None) -> bool:
	return bool(_roles(user) & ADMIN_ROLES)


def can_approve(user=None) -> bool:
	return bool(_roles(user) & APPROVER_ROLES)


def can_edit_drafts(user=None) -> bool:
	return bool(_roles(user) & EDITOR_ROLES)


def can_read(user=None) -> bool:
	return bool(_roles(user) & READER_ROLES)


def _deny(message):
	frappe.throw(message, frappe.PermissionError)


def require_admin():
	if not (_roles() & ADMIN_ROLES):
		_deny(_("Only an HQ Administrator can do this"))


def require_approver():
	if not can_approve():
		_deny(_("Only an HQ Approver (or HQ Administrator) can approve, reject or send outreach"))


def require_editor():
	if not can_edit_drafts():
		_deny(_("Only HQ Sales Users, Approvers or Administrators can change drafts"))


def require_reader():
	if not can_read():
		_deny(_("You need one of the Savyant HQ roles to see this"))


def has_app_permission():
	"""Show the Savyant HQ tile to anyone with a Savyant HQ role."""
	return frappe.session.user == "Administrator" or can_read()
