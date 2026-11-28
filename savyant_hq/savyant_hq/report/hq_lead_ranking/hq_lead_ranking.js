// Copyright (c) 2026, Savyant Systems and contributors

frappe.query_reports["HQ Lead Ranking"] = {
	filters: [
		{ fieldname: "region", label: __("Region"), fieldtype: "Select", options: ["", "UK", "Europe", "UAE", "India"] },
		{ fieldname: "priority", label: __("Priority"), fieldtype: "Select", options: ["", "HOT", "WARM", "LOW PRIORITY", "REJECT / NURTURE"] },
		{ fieldname: "erp_category", label: __("ERP Category"), fieldtype: "Select", options: ["", "ERP Replacement Opportunity", "ERP Migration Opportunity", "Accounting / Tally-Based Operations", "Excel / Manual Operations", "New ERP Implementation", "ERPNext-Specific Requirement", "ERP Integration / Customization", "Unknown / Not Verified"] },
		{ fieldname: "buying_signal_category", label: __("Signal Category"), fieldtype: "Select", options: ["", "ERP Hiring", "Warehouse & Operational Expansion", "ERP Migration", "ERPNext-Specific Intent", "Digital Transformation", "Other"] },
		{ fieldname: "industry_category", label: __("Industry"), fieldtype: "Select", options: ["", "Manufacturing", "Trading", "FMCG", "Wholesale", "Logistics", "Warehousing", "Retail", "Services", "Other"] },
		{ fieldname: "min_score", label: __("Min Score"), fieldtype: "Int" },
		{ fieldname: "sort_by", label: __("Sort By"), fieldtype: "Select", options: ["Lead Score", "Conversion Estimate", "Newest"], default: "Lead Score" },
		{ fieldname: "include_dnc", label: __("Include Do Not Contact"), fieldtype: "Check" },
	],
};
