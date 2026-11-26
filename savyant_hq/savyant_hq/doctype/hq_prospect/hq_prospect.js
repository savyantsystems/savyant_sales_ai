// Copyright (c) 2026, Savyant Systems and contributors

frappe.ui.form.on("HQ Prospect", {
	refresh(frm) {
		if (frm.is_new()) return;
		const domains = [...new Set((frm.doc.evidence || []).map((e) => e.source_domain).filter(Boolean))];
		const color = domains.length >= 2 ? "green" : "orange";
		frm.set_intro(
			__("Evidence from {0} independent domain(s): {1}", [domains.length, domains.join(", ") || __("none")]) +
				(frm.doc.do_not_contact ? " · " + __("DO NOT CONTACT") : ""),
			frm.doc.do_not_contact ? "red" : color
		);
		frm.add_custom_button(__("Drafts"), () => frappe.set_route("List", "HQ Outreach Draft", { prospect: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Agent Tasks"), () => frappe.set_route("List", "HQ Agent Task", { prospect: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Replies"), () => frappe.set_route("List", "HQ Reply", { prospect: frm.doc.name }), __("View"));
	},
});
