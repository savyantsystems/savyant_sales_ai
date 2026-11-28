// Copyright (c) 2026, Savyant Systems and contributors

frappe.listview_settings["HQ Prospect"] = {
	add_fields: ["qualification_status", "priority", "do_not_contact"],
	get_indicator(doc) {
		if (doc.do_not_contact) return [__("Do Not Contact"), "red", "do_not_contact,=,1"];
		if (doc.priority === "HOT") return [__("HOT"), "red", "priority,=,HOT"];
		if (doc.priority === "WARM") return [__("WARM"), "orange", "priority,=,WARM"];
		const map = { Qualified: "green", Rejected: "gray", "Needs More Information": "yellow", Pending: "blue" };
		return [__(doc.qualification_status), map[doc.qualification_status] || "gray", `qualification_status,=,${doc.qualification_status}`];
	},
};
