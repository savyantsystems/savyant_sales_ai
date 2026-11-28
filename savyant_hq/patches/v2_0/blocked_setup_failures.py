"""Tasks that failed only because the Anthropic API key was missing are setup problems, not agent failures."""

import frappe


def execute():
	frappe.db.sql(
		"""update `tabHQ Agent Task` set status='Blocked'
		where status='Failed' and (error like %s or error like %s or error like %s or error like %s)""",
		("%API key is not set%", "%Claude API 401%", "%Claude API 403%", "%Claude API 404%"),
	)
	from savyant_hq.monitoring import performance_tracker

	for day in frappe.db.sql_list("select distinct date(creation) from `tabHQ Agent Task` where status='Blocked'"):
		performance_tracker.update(day)
