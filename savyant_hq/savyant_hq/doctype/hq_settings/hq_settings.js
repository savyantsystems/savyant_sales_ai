// Copyright (c) 2026, Savyant Systems and contributors

frappe.ui.form.on("HQ Settings", {
	refresh(frm) {
		frm.add_custom_button(__("HQ Overview"), () => frappe.set_route("hq-overview"));
		frm.add_custom_button(__("Agent Map"), () => frappe.set_route("hq-agent-map"));
		frm.add_custom_button(__("Knowledge Base"), () => frappe.set_route("List", "HQ Knowledge Item"));
		frm.add_custom_button(__("Run Now"), () => {
			const go = () => window.hq_run_dialog(() => frappe.set_route("hq-agent-map"));
			frm.is_dirty() ? frm.save().then(go) : go();
		}).addClass("btn-primary");

		frm.add_custom_button(__("Test AI Connection"), () => {
			const go = () =>
				frappe.call({ method: "savyant_hq.api.test_ai_connection", type: "POST", freeze: true }).then((r) => {
					const m = r.message;
					const rows = m.configured.map((c) => `<li>${frappe.utils.escape_html(c.model)}: ${c.available ? "✅ " + __("answers") : "❌ " + frappe.utils.escape_html(c.error || __("not available for this key"))}</li>`).join("");
					frappe.msgprint({
						title: __("{0}: connected", [m.provider]),
						indicator: m.configured.every((c) => c.available) ? "green" : "orange",
						message: `<p>${__("Configured models")}:</p><ul>${rows}</ul><p class="text-muted small">${__("Models your key can use")}: ${frappe.utils.escape_html(m.available.join(", "))}</p>`,
					});
				});
			frm.is_dirty() ? frm.save().then(go) : go();
		});
		frm.add_custom_button(__("Delete Simulation Data"), () =>
			frappe.confirm(__("Delete every [SIM] company, its drafts and reviews, and all simulation runs?"), () =>
				frappe.call({ method: "savyant_hq.ai.simulator.delete_simulation_data", type: "POST" }).then((r) =>
					frappe.msgprint(__("Deleted {0} companies, {1} drafts and {2} runs.", [r.message.prospects, r.message.drafts, r.message.runs]))
				)
			)
		);
		if (frm.doc.simulation_mode) {
			frm.dashboard.set_headline_alert(__("Simulation Mode is ON: runs use labelled sample data ([SIM] companies, .example addresses) and cost nothing. No real research happens."), "yellow");
		}
		frm.set_intro(
			frm.doc.dry_run
				? __("Dry Run is ON: agents research, qualify, score, draft and review, but no email can be sent.")
				: __("Dry Run is OFF: a person can send approved emails. Nothing is ever sent automatically."),
			frm.doc.dry_run ? "blue" : "orange"
		);
	},
	validate(frm) {
		const total = ["w_buying_intent", "w_icp_fit", "w_migration", "w_size_growth", "w_decision_maker", "w_signal_strength", "w_evidence"].reduce((a, f) => a + (frm.doc[f] || 0), 0);
		if (total !== 100) frappe.throw(__("Lead score weights must add up to 100 (now {0})", [total]));
	},
});
