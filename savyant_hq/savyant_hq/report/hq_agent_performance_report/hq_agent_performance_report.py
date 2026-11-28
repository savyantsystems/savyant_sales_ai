# Copyright (c) 2026, Savyant Systems and contributors

import frappe
from frappe import _
from frappe.utils import add_days, today


def execute(filters=None):
	f = filters or {}
	vals = {"from": f.get("from_date") or add_days(today(), -29), "to": f.get("to_date") or today()}
	cond = " and agent = %(agent)s" if f.get("agent") else ""
	if f.get("agent"):
		vals["agent"] = f["agent"]
	data = frappe.db.sql(
		f"""select reporting_date, agent, total_tasks, successful_tasks, failed_tasks, success_rate,
		100 - success_rate as failure_rate, avg_execution_time, token_consumption, api_cost, quality_score, performance_notes
		from `tabHQ Agent Performance` where reporting_date between %(from)s and %(to)s {cond}
		order by reporting_date desc, agent asc""",
		vals,
		as_dict=True,
	)
	columns = [
		{"label": _("Date"), "fieldname": "reporting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Agent"), "fieldname": "agent", "fieldtype": "Link", "options": "HQ Agent", "width": 170},
		{"label": _("Tasks"), "fieldname": "total_tasks", "fieldtype": "Int", "width": 70},
		{"label": _("Succeeded"), "fieldname": "successful_tasks", "fieldtype": "Int", "width": 90},
		{"label": _("Failed"), "fieldname": "failed_tasks", "fieldtype": "Int", "width": 70},
		{"label": _("Success Rate"), "fieldname": "success_rate", "fieldtype": "Percent", "width": 100},
		{"label": _("Failure Rate"), "fieldname": "failure_rate", "fieldtype": "Percent", "width": 100},
		{"label": _("Avg Time (s)"), "fieldname": "avg_execution_time", "fieldtype": "Float", "width": 100},
		{"label": _("Tokens"), "fieldname": "token_consumption", "fieldtype": "Int", "width": 100},
		{"label": _("Cost (USD)"), "fieldname": "api_cost", "fieldtype": "Currency", "options": "USD", "width": 100},
		{"label": _("Quality Score"), "fieldname": "quality_score", "fieldtype": "Percent", "width": 100},
		{"label": _("Notes"), "fieldname": "performance_notes", "fieldtype": "Data", "width": 260},
	]
	by_day = {}
	for r in data:
		by_day[str(r.reporting_date)] = by_day.get(str(r.reporting_date), 0) + (r.api_cost or 0)
	days = sorted(by_day)
	chart = {"data": {"labels": days, "datasets": [{"name": _("Cost (USD)"), "values": [round(by_day[d], 4) for d in days]}]}, "type": "bar", "colors": ["#2a78d6"]}
	return columns, data, None, chart
