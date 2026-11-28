// Copyright (c) 2026, Savyant Systems and contributors

frappe.query_reports["HQ Pipeline Analytics"] = {
	filters: [
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: ["Region", "ERP", "Industry"], default: "Region" },
		{ fieldname: "period", label: __("Period"), fieldtype: "Select", options: ["today", "7d", "30d", "month", "all"], default: "all" },
	],
};
