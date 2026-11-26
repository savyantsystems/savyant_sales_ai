# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, validate_email_address

from savyant_hq.engine.utils import dedupe_key, domain_of, root_domain

MIN_SOURCES = 2


class HQProspect(Document):
	def validate(self):
		self.dedupe_key = dedupe_key(self.company_name, self.country)
		self.website_domain = root_domain(domain_of(self.website)) if self.website else None

		for row in self.evidence:
			row.source_domain = root_domain(domain_of(row.source_url))
			if not row.found_on:
				row.found_on = now_datetime()

		if self.contact_email:
			self.contact_email = self.contact_email.strip()
			if not validate_email_address(self.contact_email):
				frappe.throw(_("Contact Email {0} is not a valid email address").format(self.contact_email))

		# The two-source rule is enforced here, so neither an agent nor a person can skip it.
		if self.verified:
			domains = self.distinct_evidence_domains()
			if len(domains) < MIN_SOURCES:
				frappe.throw(
					_("A prospect can be marked Verified only with evidence from at least {0} independent domains. Found: {1}").format(
						MIN_SOURCES, ", ".join(domains) or _("none")
					)
				)

		if self.fit_score is not None:
			self.fit_score = max(0, min(100, int(self.fit_score or 0)))

	def distinct_evidence_domains(self):
		return sorted({row.source_domain for row in self.evidence if row.source_domain})
