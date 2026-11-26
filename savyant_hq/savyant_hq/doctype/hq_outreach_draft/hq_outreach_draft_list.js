frappe.listview_settings["HQ Outreach Draft"] = {
	add_fields: ["status", "channel"],
	get_indicator(doc) {
		const colors = { Draft: "gray", "Pending Approval": "orange", Approved: "blue", Sent: "green", Rejected: "red" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};
