// Copyright (c) 2026, Savyant Systems and contributors

frappe.ui.form.on("HQ Outreach Draft", {
	refresh(frm) {
		if (frm.is_new()) return;
		const d = frm.doc;
		const approver = frappe.user.has_role(["HQ Approver", "HQ Administrator", "System Manager"]);
		const call = (method, args) => {
			const go = () => frm.call(method, args || {}).then(() => frm.reload_doc());
			return frm.is_dirty() ? frm.save().then(go) : go();
		};
		const ask = (method, label, field) =>
			frappe.prompt({ fieldname: "v", fieldtype: "Small Text", label, reqd: 1 }, (v) => call(method, { [field]: v.v }), label);

		const intro = {
			Draft: __("In agent review (Agent 4: {0}). It reaches the approval queue only after review.", [d.agent4_status]),
			"Pending Approval": d.agent4_status === "Manual Review" ? __("Agent 4 could not approve this within the revision limit: please review carefully.") : __("Approved by Agent 4. Review, edit if needed, then approve or reject. Approving does not send anything."),
			Approved: __("Approved by {0}. Send it, or mark it as sent if you sent it yourself.", [d.approved_by]),
		}[d.status];
		if (intro) frm.set_intro(intro, d.status === "Approved" ? "green" : "orange");
		frm.add_custom_button(__("Review Workspace"), () => frappe.set_route("hq-outreach"));
		if (!approver) return;

		if (d.status === "Pending Approval") {
			frm.add_custom_button(__("Approve for Human Sending"), () => call("approve")).addClass("btn-primary");
			frm.add_custom_button(__("Request Revision"), () => ask("request_revision", __("What should change?"), "feedback"));
		}
		if (["Draft", "Pending Approval", "Approved"].includes(d.status)) frm.add_custom_button(__("Reject"), () => ask("reject", __("Reason"), "reason"));
		if (d.status === "Approved") {
			frm.add_custom_button(__("Mark as Sent"), () => call("mark_sent"));
			frm.add_custom_button(__("Copy Message"), () => frappe.utils.copy_to_clipboard(`${d.subject || ""}\n\n${d.body || ""}`));
			if (d.channel === "Email") frm.add_custom_button(__("Send Email"), () => frappe.confirm(__("Send this email to {0} now?", [d.to_email]), () => call("send_email"))).addClass("btn-primary");
		}
	},
});
