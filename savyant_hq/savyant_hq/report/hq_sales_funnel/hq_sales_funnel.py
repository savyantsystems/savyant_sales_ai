# Copyright (c) 2026, Savyant Systems and contributors

from frappe import _

from savyant_hq.monitoring import analytics


def execute(filters=None):
	period = (filters or {}).get("period") or "30d"
	f = analytics.funnel(period)
	first = max(1, f["Discovered"])
	data = [{"stage": _(k), "count": v, "of_discovered": round(v / first * 100, 1)} for k, v in f.items()]
	columns = [
		{"label": _("Stage"), "fieldname": "stage", "fieldtype": "Data", "width": 200},
		{"label": _("Count"), "fieldname": "count", "fieldtype": "Int", "width": 100},
		{"label": _("% of Discovered"), "fieldname": "of_discovered", "fieldtype": "Percent", "width": 130},
	]
	chart = {
		"data": {"labels": [d["stage"] for d in data], "datasets": [{"name": _("Count"), "values": [d["count"] for d in data]}]},
		"type": "bar",
		"colors": ["#2a78d6"],
	}
	note = _("Approved drafts are counted separately from sent emails; an approved draft is not a sent email.")
	return columns, data, note, chart
