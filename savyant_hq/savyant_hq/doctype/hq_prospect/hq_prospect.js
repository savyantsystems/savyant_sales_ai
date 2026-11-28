// Copyright (c) 2026, Savyant Systems and contributors

frappe.ui.form.on("HQ Prospect", {
	refresh(frm) {
		if (frm.is_new()) return;
		const d = frm.doc;
		const domains = [...new Set((d.evidence || []).map((e) => e.source_domain).filter(Boolean))];
		const parts = [
			__("Qualification: {0}", [d.qualification_status]),
			d.priority ? __("Score {0}/100 ({1})", [d.fit_score, d.priority]) : null,
			d.conversion_probability ? __("Est. conversion {0}% (AI estimate)", [d.conversion_probability]) : null,
			__("Evidence from {0} independent domain(s): {1}", [domains.length, domains.join(", ") || __("none")]),
			d.do_not_contact ? __("DO NOT CONTACT") : null,
		].filter(Boolean);
		const color = d.do_not_contact || d.qualification_status === "Rejected" ? "red" : d.qualification_status === "Qualified" ? "green" : "orange";
		frm.set_intro(parts.join(" · "), color);

		frm.add_custom_button(__("Company Intelligence"), () =>
			frappe.db.get_value("HQ Company Intelligence", { prospect: d.name }, "name").then((r) =>
				r.message && r.message.name ? frappe.set_route("Form", "HQ Company Intelligence", r.message.name) : frappe.msgprint(__("No intelligence yet."))
			)
		);
		frm.add_custom_button(__("Lead Score"), () => frappe.set_route("List", "HQ Lead Score", { prospect: d.name }), __("View"));
		frm.add_custom_button(__("Contacts"), () => frappe.set_route("List", "HQ Contact", { prospect: d.name }), __("View"));
		frm.add_custom_button(__("Drafts"), () => frappe.set_route("List", "HQ Outreach Draft", { prospect: d.name }), __("View"));
		frm.add_custom_button(__("Agent Tasks"), () => frappe.set_route("List", "HQ Agent Task", { prospect: d.name }), __("View"));
		frm.add_custom_button(__("Replies"), () => frappe.set_route("List", "HQ Reply", { prospect: d.name }), __("View"));
		if (d.erpnext_lead) frm.add_custom_button(__("ERPNext Lead"), () => frappe.set_route("Form", "Lead", d.erpnext_lead), __("View"));
	},
});
