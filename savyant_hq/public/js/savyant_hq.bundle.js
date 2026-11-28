// Savyant HQ: helpers shared by the HQ desk pages and forms.

// Run Now dialog shared by the HQ pages (all regions, or one region / a small test batch)
window.hq_run_dialog = function (after) {
	frappe.call("savyant_hq.api.get_ai_engine").then((r) => show(r.message));

	function show(engine) {
		const esc = frappe.utils.escape_html;
		const sim = engine.mode === "simulation";
		const banner = sim
			? `<div class="alert alert-warning" style="margin-bottom:10px"><b>${__("AI engine")}: ${esc(engine.label)}</b><br>${__("Companies and research will be sample data. Switch off Simulation Mode to use your real AI provider.")}
				<div style="margin-top:8px"><button class="btn btn-xs btn-default hq-sim-off">${__("Use real AI instead")}</button></div></div>`
			: `<div class="alert ${engine.key_set ? "alert-info" : "alert-danger"}" style="margin-bottom:10px"><b>${__("AI engine")}: ${esc(engine.label)}</b><br>${
					engine.key_set ? __("Agents will research real companies on the internet. This uses your API quota.") : __("No API key is saved for this provider. Add it in HQ Settings › AI Provider.")
			  }</div>`;
		const d = new frappe.ui.Dialog({
			title: __("Run the AI sales team"),
			fields: [
				{ fieldtype: "HTML", fieldname: "engine", options: banner },
				{ fieldname: "mode", fieldtype: "Select", label: __("Size"), options: ["Small run (one region, few items)", "Full run (all enabled regions)"], default: "Small run (one region, few items)" },
				{ fieldname: "region", fieldtype: "Select", label: __("Region"), options: ["UK", "India", "Europe", "UAE"], default: "UK", depends_on: "eval:(doc.mode || '').indexOf('Small') === 0" },
				{ fieldname: "limit", fieldtype: "Int", label: __("Max items per stage"), default: 2, depends_on: "eval:(doc.mode || '').indexOf('Small') === 0" },
				{ fieldtype: "HTML", options: `<p class="text-muted small">${__("Nothing is ever sent by a run. Drafts wait for human approval.")}</p>` },
			],
			primary_action_label: __("Start"),
			primary_action: (v) => {
				const small = (v.mode || "").startsWith("Small");
				frappe
					.call({ method: "savyant_hq.api.run_now", type: "POST", args: { regions: small && v.region ? v.region : null, limit: small ? v.limit : null } })
					.then((r) => {
						d.hide();
						frappe.show_alert({ message: __("Run {0} started on {1}", [r.message, engine.label]), indicator: "green" });
						after && after(r.message);
					});
			},
		});
		d.show();
		d.$wrapper.find(".hq-sim-off").on("click", () =>
			frappe.call({ method: "savyant_hq.api.set_simulation_mode", type: "POST", args: { on: 0 } }).then(() => {
				d.hide();
				frappe.show_alert({ message: __("Simulation Mode is off"), indicator: "blue" });
				window.hq_run_dialog(after);
			})
		);
	}
};
