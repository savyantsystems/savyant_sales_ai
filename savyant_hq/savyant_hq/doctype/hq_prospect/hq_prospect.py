# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, validate_email_address

from savyant_hq.utils import dedupe_key, domain_of, root_domain

MIN_SOURCES = 2


class HQProspect(Document):
	def validate(self):
		self.dedupe_key = dedupe_key(self.company_name, self.country)
		self.website_domain = root_domain(domain_of(self.website)) if self.website else None
		if not self.first_discovered:
			self.first_discovered = now_datetime()

		for row in self.evidence:
			row.source_domain = root_domain(domain_of(row.source_url))
			if not row.found_on:
				row.found_on = now_datetime()

		for field in ("contact_email", "business_email"):
			value = (self.get(field) or "").strip()
			if value and not validate_email_address(value):
				frappe.throw(_("{0} {1} is not a valid email address").format(self.meta.get_label(field), value))

		# The two-source rule is enforced here, so neither an agent nor a person can skip it.
		if self.verified:
			domains = self.distinct_evidence_domains()
			if len(domains) < MIN_SOURCES:
				frappe.throw(
					_("A prospect can be Verified only with evidence from at least {0} independent domains. Found: {1}").format(
						MIN_SOURCES, ", ".join(domains) or _("none")
					)
				)
		if self.fit_score is not None:
			self.fit_score = max(0, min(100, int(self.fit_score or 0)))
		if self.do_not_contact:
			self.outreach_ready = 0

	def on_update(self):
		before = self.get_doc_before_save()
		if self.do_not_contact and (not before or not before.do_not_contact):
			from savyant_hq.sales.outreach_generator import reject_open_drafts

			reject_open_drafts(self.name, "Prospect marked Do Not Contact")

	def distinct_evidence_domains(self):
		return sorted({row.source_domain for row in self.evidence if row.source_domain})
