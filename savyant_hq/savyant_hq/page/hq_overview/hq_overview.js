// Savyant HQ: overview dashboard (daily target, funnel, regions, ERP opportunities, agents, spend)

frappe.pages["hq-overview"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("HQ Overview"), single_column: true });
	wrapper.hq = new HQOverview(page);
};
frappe.pages["hq-overview"].on_page_show = (wrapper) => wrapper.hq && wrapper.hq.refresh();

class HQOverview {
	constructor(page) {
		this.page = page;
		this.period = "today";
		this.period_field = page.add_field({
			fieldname: "period",
			label: __("Period"),
			fieldtype: "Select",
			options: [
				{ value: "today", label: __("Today") },
				{ value: "7d", label: __("Last 7 days") },
				{ value: "30d", label: __("Last 30 days") },
				{ value: "month", label: __("This month") },
				{ value: "all", label: __("All time") },
			],
			default: "today",
			change: () => {
				this.period = this.period_field.get_value() || "today";
				this.refresh();
			},
		});
		if (frappe.user.has_role(["HQ Administrator", "System Manager"])) {
			page.set_primary_action(__("Run Now"), () => hq_run_dialog(() => this.refresh()), "play");
		}
		page.add_inner_button(__("Office (3D)"), () => frappe.set_route("hq-office"));
		page.add_inner_button(__("Live Activity"), () => frappe.set_route("hq-live"));
		page.add_inner_button(__("Outreach Drafts"), () => frappe.set_route("hq-outreach"));
		this.$body = $(`<div class="hq-page"></div>`).appendTo(page.body);
		frappe.realtime.on("hq_agent_event", (d) => {
			if (d.type === "run" || d.step_type === "Milestone") this.refresh_soon();
		});
		this.refresh();
	}

	refresh_soon() {
		clearTimeout(this._t);
		this._t = setTimeout(() => this.refresh(), 3000);
	}

	refresh() {
		return frappe.call("savyant_hq.api.get_overview", { period: this.period }).then((r) => this.render(r.message));
	}

	render(d) {
		const o = d.overview, f = o.funnel, esc = frappe.utils.escape_html;
		const pct = Math.min(100, Math.round((o.qualified_today / Math.max(1, o.daily_target)) * 100));
		const money = (v) => (v == null ? "-" : "$" + Number(v).toFixed(2));
		const tile = (v, l, s, route) =>
			`<div class="hq-tile ${route ? "link" : ""}" ${route ? `data-route='${JSON.stringify(route)}'` : ""}><div class="v">${esc(String(v))}</div><div class="l">${l}</div>${s ? `<div class="s">${s}</div>` : ""}</div>`;

		this.$body.html(`
			<div class="hq-card" style="margin-bottom:14px">
				<h6>${__("Daily qualified lead target")}</h6>
				<div class="hq-target">
					<div class="big">${o.qualified_today} <span class="text-muted" style="font-size:16px;font-weight:500">/ ${o.daily_target}</span></div>
					<div class="hq-progress" title="${pct}%"><div style="width:${pct}%"></div></div>
					<span class="hq-pill ${d.engine.mode === "simulation" ? "warn" : "good"}" title="${__("Change in HQ Settings")}"><i></i>${__("AI engine")}: ${esc(d.engine.label)}</span>
					<span class="hq-pill ${o.dry_run ? "warn" : "good"}"><i></i>${o.dry_run ? __("Dry Run ON: nothing can be sent") : __("Dry Run OFF: sending still needs a person")}</span>
				</div>
			</div>
			<div class="hq-tiles">
				${tile(f.Discovered, __("Leads discovered"), null, ["List", "HQ Prospect", {}])}
				${tile(f.Qualified, __("Qualified"), __("{0} need info · {1} rejected", [o.needs_info, o.rejected]), ["List", "HQ Prospect", { qualification_status: "Qualified" }])}
				${tile(o.hot, __("Hot leads"), null, ["List", "HQ Prospect", { priority: "HOT" }])}
				${tile(o.warm, __("Warm leads"), null, ["List", "HQ Prospect", { priority: "WARM" }])}
				${tile(o.pending_approval, __("Drafts pending approval"), o.manual_review ? __("{0} need manual review", [o.manual_review]) : "", ["hq-outreach"])}
				${tile(o.approved_drafts, __("Approved drafts"), __("not yet sent"), ["List", "HQ Outreach Draft", { status: "Approved" }])}
				${tile(money(o.spent_today), __("AI spend today"), o.budget ? __("of {0} budget", [money(o.budget)]) : __("no budget set"))}
				${tile(money(o.cost_per_qualified_lead), __("Cost per qualified lead"), __("this period"))}
			</div>
			<div class="hq-grid cols-2" style="margin-bottom:14px">
				<div class="hq-card"><h6>${__("Sales funnel")} <a href="/desk/query-report/HQ Sales Funnel">${__("Report")}</a></h6><div class="funnel"></div></div>
				<div class="hq-card"><h6>${__("Regional distribution")}</h6>${this.legend()}<div class="regions"></div></div>
			</div>
			<div class="hq-grid cols-2" style="margin-bottom:14px">
				<div class="hq-card"><h6>${__("ERP opportunity")} <a href="/desk/query-report/HQ Pipeline Analytics">${__("Report")}</a></h6>${this.legend()}<div class="erp"></div></div>
				<div class="hq-card"><h6>${__("Industry")}</h6>${this.legend()}<div class="industry"></div></div>
			</div>
			<div class="hq-grid cols-2">
				<div class="hq-card"><h6>${__("Agent performance (latest day)")} <a href="/desk/query-report/HQ Agent Performance Report">${__("History")}</a></h6><div class="perf"></div></div>
				<div class="hq-card"><h6>${__("AI spend per day, last 14 days (USD)")}</h6><div class="spend"></div></div>
			</div>
		`);
		this.$body.find("[data-route]").on("click", (e) => frappe.set_route(...JSON.parse(e.currentTarget.dataset.route)));

		this.bars(this.$body.find(".funnel"), Object.entries(f).map(([k, v]) => ({ name: __(k), a: v })), false);
		this.bars(this.$body.find(".regions"), Object.entries(d.distribution.region).map(([k, v]) => ({ name: k, a: v.discovered, b: v.qualified })), true);
		this.bars(this.$body.find(".erp"), Object.entries(d.distribution.erp).filter(([, v]) => v.discovered).map(([k, v]) => ({ name: k, a: v.discovered, b: v.qualified })), true);
		this.bars(this.$body.find(".industry"), Object.entries(d.distribution.industry).filter(([, v]) => v.discovered).map(([k, v]) => ({ name: k, a: v.discovered, b: v.qualified })), true);
		this.perf(d);
		this.spend(d.spend_by_day);
	}

	legend() {
		return `<div class="hq-legend"><span><i style="background:var(--hq-s1)"></i>${__("Discovered")}</span><span><i style="background:var(--hq-s2)"></i>${__("Qualified")}</span></div>`;
	}

	bars($el, rows, two) {
		if (!rows.length) {
			$el.html(`<div class="text-muted small">${__("No data for this period yet.")}</div>`);
			return;
		}
		const max = Math.max(1, ...rows.map((r) => Math.max(r.a || 0, r.b || 0)));
		const esc = frappe.utils.escape_html;
		$el.html(
			`<div class="hq-bars">` +
				rows
					.map((r) => {
						const tip = two ? `${r.name}: ${r.a} ${__("discovered")}, ${r.b} ${__("qualified")}` : `${r.name}: ${r.a}`;
						return `<div class="hq-bar-row" title="${esc(tip)}"><span class="name">${esc(r.name)}</span><div class="hq-bar-track">
							<div class="hq-bar s1" style="width:${((r.a || 0) / max) * 100}%"></div>
							${two ? `<div class="hq-bar s2" style="width:${((r.b || 0) / max) * 100}%"></div>` : ""}
						</div><span class="val">${two ? `${r.a} / ${r.b}` : r.a}</span></div>`;
					})
					.join("") +
				`</div>`
		);
	}

	perf(d) {
		const rows = d.performance || [];
		const last = rows.length ? rows[rows.length - 1].reporting_date : null;
		const today = rows.filter((r) => r.reporting_date === last);
		const $el = this.$body.find(".perf");
		if (!today.length) {
			$el.html(`<div class="text-muted small">${__("No agent activity recorded yet. Click Run Now.")}</div>`);
			return;
		}
		const esc = frappe.utils.escape_html;
		$el.html(`<div class="text-muted small" style="margin-bottom:6px">${frappe.datetime.str_to_user(last)}</div>
			<table class="hq-table"><tr><th>${__("Agent")}</th><th class="num">${__("Tasks")}</th><th class="num">${__("Success")}</th><th class="num">${__("Avg s")}</th><th class="num">${__("Tokens")}</th><th class="num">${__("Cost $")}</th><th class="num">${__("Quality")}</th></tr>
			${today
				.map(
					(r) => `<tr class="click" data-agent="${esc(r.agent)}"><td>${esc(r.agent)}</td><td class="num">${r.total_tasks}</td>
					<td class="num"><span class="hq-pill ${r.success_rate >= 90 ? "good" : r.success_rate >= 60 ? "warn" : "bad"}"><i></i>${Math.round(r.success_rate)}%</span></td>
					<td class="num">${Number(r.avg_execution_time || 0).toFixed(0)}</td><td class="num">${format_number(r.token_consumption, null, 0)}</td>
					<td class="num">${Number(r.api_cost || 0).toFixed(3)}</td><td class="num">${r.quality_score == null ? "-" : Math.round(r.quality_score) + "%"}</td></tr>`
				)
				.join("")}</table>`);
		$el.find("tr[data-agent]").on("click", (e) => frappe.set_route("List", "HQ Agent Task", { agent: e.currentTarget.dataset.agent }));
	}

	spend(rows) {
		const $el = this.$body.find(".spend");
		if (!rows || !rows.length) {
			$el.html(`<div class="text-muted small">${__("No AI spend yet.")}</div>`);
			return;
		}
		$el.html("<div></div>");
		const dark = document.documentElement.getAttribute("data-theme") === "dark";
		new frappe.Chart($el.find("div")[0], {
			type: "bar",
			height: 220,
			data: { labels: rows.map((r) => frappe.datetime.str_to_user(r.d).slice(0, 5)), datasets: [{ name: __("Spend (USD)"), values: rows.map((r) => Number(r.c).toFixed(3)) }] },
			colors: [dark ? "#3987e5" : "#2a78d6"],
			barOptions: { spaceRatio: 0.5 },
			axisOptions: { xIsSeries: true },
			tooltipOptions: { formatTooltipY: (v) => "$" + v },
		});
	}
}
