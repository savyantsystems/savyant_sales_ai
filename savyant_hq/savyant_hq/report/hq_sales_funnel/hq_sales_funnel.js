// Copyright (c) 2026, Savyant Systems and contributors

frappe.query_reports["HQ Sales Funnel"] = {
	filters: [{ fieldname: "period", label: __("Period"), fieldtype: "Select", options: ["today", "7d", "30d", "month", "all"], default: "30d" }],
};
