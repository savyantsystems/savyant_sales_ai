# Copyright (c) 2026, Savyant Systems and contributors

from frappe import _

from savyant_hq.monitoring import analytics


def execute(filters=None):
	f = filters or {}
	dim = {"Region": "region", "ERP": "erp", "Industry": "industry"}.get(f.get("group_by"), "region")
	rows = analytics.distribution(f.get("period") or "all")[dim]
	data = []
	for k, v in rows.items():
		row = {"group": k, "discovered": v["discovered"], "qualified": v["qualified"]}
		row["qualification_rate"] = round(v["qualified"] / v["discovered"] * 100, 1) if v["discovered"] else 0
		if "rejected" in v:
			row["rejected"], row["hot"] = v["rejected"], v["hot"]
		data.append(row)
	columns = [
		{"label": _(f.get("group_by") or "Region"), "fieldname": "group", "fieldtype": "Data", "width": 180},
		{"label": _("Discovered"), "fieldname": "discovered", "fieldtype": "Int", "width": 110},
		{"label": _("Qualified"), "fieldname": "qualified", "fieldtype": "Int", "width": 110},
		{"label": _("Qualification Rate"), "fieldname": "qualification_rate", "fieldtype": "Percent", "width": 140},
	]
	if dim == "region":
		columns += [{"label": _("Rejected"), "fieldname": "rejected", "fieldtype": "Int", "width": 100}, {"label": _("HOT"), "fieldname": "hot", "fieldtype": "Int", "width": 80}]
	chart = {
		"data": {"labels": [d["group"] for d in data], "datasets": [{"name": _("Discovered"), "values": [d["discovered"] for d in data]}, {"name": _("Qualified"), "values": [d["qualified"] for d in data]}]},
		"type": "bar",
		"colors": ["#2a78d6", "#eb6834"],
	}
	return columns, data, None, chart
