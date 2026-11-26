# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import validate_email_address


class HQSettings(Document):
	def validate(self):
		for field in ("max_tokens", "max_iterations", "leads_per_run", "batch_size", "followup_after_days", "web_search_max_uses"):
			if (self.get(field) or 0) < 0:
				frappe.throw(_("{0} cannot be negative").format(self.meta.get_label(field)))
		if self.min_fit_score and not (0 <= self.min_fit_score <= 100):
			frappe.throw(_("Minimum Fit Score must be between 0 and 100"))
		if self.brief_recipients:
			bad = [e for e in self.recipient_list() if not validate_email_address(e)]
			if bad:
				frappe.throw(_("Invalid brief recipient(s): {0}").format(", ".join(bad)))

	def recipient_list(self):
		return [e.strip() for e in (self.brief_recipients or "").replace("\n", ",").split(",") if e.strip()]
