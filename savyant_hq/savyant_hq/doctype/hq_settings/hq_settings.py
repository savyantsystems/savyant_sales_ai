# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, validate_email_address

WEIGHT_FIELDS = ("w_buying_intent", "w_icp_fit", "w_migration", "w_size_growth", "w_decision_maker", "w_signal_strength", "w_evidence")


class HQSettings(Document):
	def validate(self):
		for field in ("max_tokens", "max_iterations", "leads_per_run", "batch_size", "followup_after_days", "web_search_max_uses", "retry_limit", "max_revisions", "daily_lead_target", "max_employee_count", "test_batch_limit"):
			if cint(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative").format(self.meta.get_label(field)))
		if (self.daily_budget_usd or 0) < 0:
			frappe.throw(_("Daily AI Budget cannot be negative"))
		total = sum(cint(self.get(f)) for f in WEIGHT_FIELDS)
		if total != 100:
			frappe.throw(_("Lead score weights must add up to 100 (now {0})").format(total))
		for f in ("min_fit_score", "hot_threshold", "warm_threshold", "low_threshold", "review_threshold"):
			if not (0 <= cint(self.get(f)) <= 100):
				frappe.throw(_("{0} must be between 0 and 100").format(self.meta.get_label(f)))
		if not (cint(self.hot_threshold) > cint(self.warm_threshold) > cint(self.low_threshold)):
			frappe.throw(_("Priority bands must be HOT > WARM > LOW PRIORITY"))
		if self.brief_recipients:
			bad = [e for e in self.recipient_list() if not validate_email_address(e)]
			if bad:
				frappe.throw(_("Invalid brief recipient(s): {0}").format(", ".join(bad)))
		# fixed safety switches
		self.duplicate_check = 1
		self.two_source_required = 1
		self.auto_send_disabled = 1
		self.respect_robots_txt = 1

	def recipient_list(self):
		return [e.strip() for e in (self.brief_recipients or "").replace("\n", ",").split(",") if e.strip()]
