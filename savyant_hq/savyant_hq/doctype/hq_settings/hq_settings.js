// Copyright (c) 2026, Savyant Systems and contributors

frappe.ui.form.on("HQ Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Open Agent Map"), () => frappe.set_route("hq-agent-map"));
		frm.add_custom_button(__("Run Now"), () => {
			const go = () =>
				frappe.call({ method: "savyant_hq.api.run_now", type: "POST" }).then((r) => {
					frappe.show_alert({ message: __("Run {0} started", [r.message]), indicator: "green" });
					frappe.set_route("hq-agent-map");
				});
			frm.is_dirty() ? frm.save().then(go) : go();
		}).addClass("btn-primary");

		if (frm.doc.dry_run) {
			frm.set_intro(__("Dry Run is ON: agents work and drafts are created, but approved emails are not sent."), "blue");
		} else {
			frm.set_intro(__("Dry Run is OFF: approved emails will be sent from the selected Email Account."), "orange");
		}
	},
});
