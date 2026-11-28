// Savyant HQ: outreach review workspace. A person reviews, edits, approves, rejects or sends every message.

frappe.pages["hq-outreach"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Outreach Drafts"), single_column: true });
	wrapper.hq = new HQOutreach(page);
};
frappe.pages["hq-outreach"].on_page_show = (wrapper) => wrapper.hq && wrapper.hq.load();

class HQOutreach {
	constructor(page) {
		this.page = page;
		this.current = null;
		this.status = page.add_field({
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["Pending Approval", "Approved", "Draft", "Sent", "Rejected", "All"],
			default: "Pending Approval",
			change: () => this.load(),
		});
		this.search = page.add_field({ fieldname: "search", label: __("Search company or subject"), fieldtype: "Data", change: () => this.load() });
		page.add_inner_button(__("Open List"), () => frappe.set_route("List", "HQ Outreach Draft"));
		this.$body = $(`<div class="hq-page hq-review">
			<div class="hq-card hq-queue"></div>
			<div class="hq-card hq-detail"><div class="text-muted">${__("Select a draft on the left.")}</div></div>
		</div>`).appendTo(page.body);
		this.$queue = this.$body.find(".hq-queue");
		this.$detail = this.$body.find(".hq-detail");
		this.load();
	}

	load() {
		return frappe.call("savyant_hq.api.get_outreach_queue", { status: this.status.get_value() || "Pending Approval", search: this.search.get_value() }).then((r) => {
			const rows = r.message || [];
			const esc = frappe.utils.escape_html;
			if (!rows.length) {
				this.$queue.html(`<div style="padding:14px" class="text-muted">${__("Nothing here.")}</div>`);
				return;
			}
			this.$queue.html(
				rows
					.map(
						(d) => `<div class="item ${d.name === this.current ? "active" : ""}" data-name="${d.name}">
							<div class="c">${esc(d.company || d.prospect)} ${d.priority ? `<span class="hq-pill ${d.priority === "HOT" ? "bad" : "warn"}" style="float:right"><i></i>${esc(d.priority)} ${d.lead_score || ""}</span>` : ""}</div>
							<div class="s">${esc(d.subject || "")}</div>
							<div class="s">${esc(d.draft_type)} · ${__("Agent 4")}: ${esc(d.agent4_status)}${d.review_score ? " (" + d.review_score + ")" : ""}</div>
						</div>`
					)
					.join("")
			);
			this.$queue.find(".item").on("click", (e) => this.open(e.currentTarget.dataset.name));
			if (!this.current || !rows.find((r) => r.name === this.current)) this.open(rows[0].name);
		});
	}

	open(name) {
		this.current = name;
		this.$queue.find(".item").removeClass("active").filter(`[data-name="${name}"]`).addClass("active");
		frappe.call("savyant_hq.api.get_draft", { name }).then((r) => this.render(r.message));
	}

	render(m) {
		const d = m.draft, p = m.prospect, esc = frappe.utils.escape_html;
		const editable = m.can_edit && ["Draft", "Pending Approval"].includes(d.status);
		const rv = (m.reviews || [])[0];
		const pill = (s) => ({ Approved: "good", Sent: "good", Rejected: "bad", "Pending Approval": "warn", "Manual Review": "warn", "Revision Required": "warn" })[s] || "";
		this.$detail.html(`
			<div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px">
				<div><h4 style="margin:0">${esc(p.company_name)}</h4><a href="/desk/hq-prospect/${p.name}" class="small">${p.name}</a> · <a href="/desk/hq-outreach-draft/${d.name}" class="small">${d.name}</a></div>
				<div><span class="hq-pill ${pill(d.status)}"><i></i>${esc(d.status)}</span> <span class="hq-pill ${pill(d.agent4_status)}"><i></i>${__("Agent 4")}: ${esc(d.agent4_status)}</span></div>
			</div>
			${m.dry_run ? `<div class="alert alert-warning small" style="padding:6px 10px">${__("Dry Run is ON: emails cannot be sent from Savyant HQ. Approving only marks the draft as approved.")}</div>` : ""}
			${p.do_not_contact ? `<div class="alert alert-danger small" style="padding:6px 10px">${__("Do Not Contact: this prospect must not be contacted.")}</div>` : ""}
			<div class="meta">
				<div><b>${__("Contact")}</b>${m.contact ? `${esc(m.contact.contact_name)}, ${esc(m.contact.designation || "")}` : "-"}</div>
				<div><b>${__("To")}</b>${esc(d.to_email || __("No verified email"))}</div>
				<div><b>${__("Lead score")}</b>${p.fit_score ?? "-"} (${esc(p.priority || "-")})</div>
				<div><b>${__("Est. conversion")}</b>${p.conversion_probability ?? "-"}% <span class="text-muted">(${__("AI estimate")})</span></div>
				<div><b>${__("Buying signal")}</b>${esc(p.buying_signal || "-")}</div>
				<div><b>${__("Current ERP")}</b>${esc(p.current_erp || p.erp_category || "-")}</div>
				<div><b>${__("Revisions")}</b>${d.revision_count || 0}</div>
				<div><b>${__("Review score")}</b>${d.review_score ?? "-"}</div>
			</div>
			<div class="form-group"><label class="control-label">${__("Subject")}</label>
				<input class="form-control subj" ${editable ? "" : "disabled"} value="${esc(d.subject || "")}"></div>
			<div class="form-group"><label class="control-label">${__("Email body")}</label>
				<textarea class="form-control body" ${editable ? "" : "disabled"}>${esc(d.body || "")}</textarea></div>
			<div class="hq-grid cols-2" style="margin-top:8px">
				<div><h6 class="text-muted small">${__("Why this message")}</h6><div class="hq-note">${esc(d.personalization_reason || "-")}\n\n${__("Signal")}: ${esc(d.buying_signal_ref || "-")}\n${__("CTA")}: ${esc(d.recommended_cta || "-")}</div>
					<div class="hq-note" style="margin-top:6px">${(d.sources_used || "").split("\n").filter(Boolean).map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(u)}</a>`).join("<br>")}</div></div>
				<div><h6 class="text-muted small">${__("Agent 4 review")}</h6>${rv ? `<div class="hq-note"><b>${esc(rv.review_result)} · ${rv.review_score}/100</b>\n${esc(rv.feedback || "")}${rv.unsupported_claims ? "\n\n" + __("Unsupported") + ": " + esc(rv.unsupported_claims) : ""}${rv.revision_instructions && rv.review_result !== "APPROVED" ? "\n\n" + esc(rv.revision_instructions) : ""}</div>` : `<div class="hq-note">${__("Not reviewed yet.")}</div>`}</div>
			</div>
			<div class="actions"></div>
		`);
		const $a = this.$detail.find(".actions");
		const btn = (label, cls, fn) => $(`<button class="btn btn-sm ${cls}">${label}</button>`).appendTo($a).on("click", fn);
		if (editable) btn(__("Save edits"), "btn-default", () => this.save(d.name));
		if (m.can_approve && d.status === "Pending Approval") {
			btn(__("Approve for human sending"), "btn-primary", () => this.act(d.name, "approve"));
			btn(__("Request revision"), "btn-default", () => this.ask(d.name, "request_revision", __("What should change?")));
		}
		if (m.can_approve && ["Draft", "Pending Approval", "Approved"].includes(d.status)) btn(__("Reject"), "btn-default", () => this.ask(d.name, "reject", __("Reason")));
		if (m.can_approve && d.status === "Approved") {
			btn(__("Mark as Sent"), "btn-default", () => frappe.confirm(__("Mark this as sent? Use this when you sent it yourself (e.g. LinkedIn or your mailbox)."), () => this.act(d.name, "mark_sent")));
			if (d.channel === "Email" && !m.dry_run) btn(__("Send email now"), "btn-primary", () => frappe.confirm(__("Send this email to {0} now?", [esc(d.to_email || "")]), () => this.act(d.name, "send_email")));
			btn(__("Copy message"), "btn-default", () => frappe.utils.copy_to_clipboard(`${d.subject}\n\n${d.body}`));
		}
		if (!m.can_approve) $a.append(`<span class="text-muted small">${__("Only HQ Approvers can approve, reject or send.")}</span>`);
	}

	save(name) {
		return frappe
			.call({ method: "savyant_hq.api.save_draft", type: "POST", args: { name, subject: this.$detail.find(".subj").val(), body: this.$detail.find(".body").val() } })
			.then(() => frappe.show_alert({ message: __("Saved"), indicator: "green" }));
	}

	ask(name, action, label) {
		frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label, reqd: 1 }, (v) => this.act(name, action, v.reason), label);
	}

	act(name, action, reason) {
		const go = () => frappe.call({ method: "savyant_hq.api.draft_action", type: "POST", args: { name, action, reason } });
		const editable = !this.$detail.find(".body").prop("disabled");
		(editable && action === "approve" ? this.save(name).then(go) : go()).then(() => {
			frappe.show_alert({ message: __("Done"), indicator: "green" });
			this.load().then(() => this.open(name));
		});
	}
}
