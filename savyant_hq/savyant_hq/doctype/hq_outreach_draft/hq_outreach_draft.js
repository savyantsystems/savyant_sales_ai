// Copyright (c) 2026, Savyant Systems and contributors

frappe.ui.form.on("HQ Outreach Draft", {
	refresh(frm) {
		if (frm.is_new()) return;
		const can = frappe.user.has_role("HQ Approver") || frappe.user.has_role("System Manager");
		const call = (method, args) => {
			const go = () => frm.call(method, args || {}).then(() => frm.reload_doc());
			return frm.is_dirty() ? frm.save().then(go) : go();
		};

		if (frm.doc.status === "Pending Approval") {
			frm.set_intro(__("Review and edit the message, then Approve or Reject. Nothing is sent without approval."), "orange");
		}

		if (!can) return;

		if (frm.doc.status === "Pending Approval") {
			frm.add_custom_button(__("Approve"), () => call("approve")).addClass("btn-primary");
			frm.add_custom_button(__("Reject"), () =>
				frappe.prompt(
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
					(v) => call("reject", { reason: v.reason }),
					__("Reject Draft"),
					__("Reject")
				)
			);
		}
		if (frm.doc.status === "Approved" && frm.doc.channel === "Email") {
			frm.add_custom_button(__("Send Now"), () => call("send_now"));
		}
		if (frm.doc.status === "Approved" && frm.doc.channel === "LinkedIn") {
			frm.add_custom_button(__("Copy Message"), () => frappe.utils.copy_to_clipboard(frm.doc.body));
			frm.add_custom_button(__("Mark as Sent"), () => call("mark_sent")).addClass("btn-primary");
		}
	},
});
