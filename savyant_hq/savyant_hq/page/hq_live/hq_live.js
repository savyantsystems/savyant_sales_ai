// Savyant HQ: live agent activity. Realtime events (frappe.realtime), with history loaded once on open.

frappe.pages["hq-live"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Live Agent Activity"), single_column: true });
	wrapper.hq = new HQLive(page);
};

class HQLive {
	constructor(page) {
		this.page = page;
		this.paused = false;
		page.add_inner_button(__("Agent Map"), () => frappe.set_route("hq-agent-map"));
		page.add_inner_button(__("Office (3D)"), () => frappe.set_route("hq-office"));
		this.pause_btn = page.add_inner_button(__("Pause"), () => this.toggle());
		this.$body = $(`<div class="hq-page">
			<div class="hq-card" style="margin-bottom:12px"><span class="status text-muted small"></span></div>
			<div class="hq-card"><h6>${__("Business events")}</h6><div class="feed"></div></div>
		</div>`).appendTo(page.body);
		this.$feed = this.$body.find(".feed");
		this.$status = this.$body.find(".status");
		this.load();
		frappe.realtime.on("hq_agent_event", (d) => this.on_event(d));
	}

	toggle() {
		this.paused = !this.paused;
		this.pause_btn.text(this.paused ? __("Resume") : __("Pause"));
	}

	load() {
		frappe.call("savyant_hq.api.get_live_events", { limit: 120 }).then((r) => {
			const rows = r.message || [];
			this.$feed.html(rows.length ? "" : `<div class="text-muted small">${__("No activity yet. Start a run from HQ Overview.")}</div>`);
			rows.forEach((e) => this.add({ agent: e.agent, step_type: e.step_type, snippet: e.content, ts: e.creation }, false, true));
			this.set_status();
		});
	}

	set_status(text) {
		const live = frappe.realtime.socket && frappe.realtime.socket.connected;
		this.$status.text(text || (live ? __("Live: new events appear as they happen.") : __("Realtime connection is not available; reload the page to see new events.")));
	}

	on_event(d) {
		if (this.paused) return;
		if (d.type === "run") {
			this.add({ agent: "HQ", step_type: "Milestone", snippet: __("Run {0}: {1}", [d.run, d.status]), ts: frappe.datetime.now_datetime() }, true);
			return;
		}
		if (d.type === "log" && ["Milestone", "Error", "Budget"].includes(d.step_type)) this.add(d, true);
	}

	add(d, live, append) {
		const esc = frappe.utils.escape_html;
		const time = d.ts ? moment(d.ts).format("HH:mm:ss") : "";
		const html = `<div class="hq-feed-row ${d.step_type !== "Milestone" ? "err" : ""} ${live ? "new" : ""}">
			<span class="t">${time}</span><span class="a">${esc(d.agent || "HQ")}</span><span class="m">${esc((d.snippet || "").slice(0, 400))}</span></div>`;
		if (append) this.$feed.append(html);
		else this.$feed.prepend(html);
		const rows = this.$feed.children();
		if (rows.length > 300) rows.slice(300).remove();
	}
}
