// Savyant HQ: live agent map + sped-up replay of any run

frappe.pages["hq-agent-map"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("HQ Agent Map"),
		single_column: true,
	});
	wrapper.hq_map = new HQAgentMap(page, wrapper);
};

frappe.pages["hq-agent-map"].on_page_show = function (wrapper) {
	if (wrapper.hq_map) wrapper.hq_map.refresh();
};

const HQ_BOX = { w: 172, h: 64, gapX: 190, gapY: 118, x0: 16, y0: 28, cols: 4 };
const HQ_TOOL = { x: 812, w: 172, h: 24, gap: 30, y0: 16 };

class HQAgentMap {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.data = null;
		this.replay_token = 0;
		this.replaying = false;
		this.timers = {};

		this.page.set_primary_action(__("Run Now"), () => this.run_now(), "play");
		this.page.add_inner_button(__("Replay Run"), () => this.replay());
		this.page.add_inner_button(__("Stop Replay"), () => this.stop_replay());
		this.page.add_inner_button(__("Refresh"), () => this.refresh());
		this.run_field = this.page.add_field({
			fieldname: "run",
			label: __("Run to replay"),
			fieldtype: "Link",
			options: "HQ Run",
		});

		this.make_layout();
		this.bind_realtime();
		this.refresh();
	}

	make_layout() {
		$(this.page.body).html(`
			<style>
				.hq-wrap { display: grid; grid-template-columns: minmax(0, 1fr) 330px; gap: 16px; padding: 4px 0 24px; }
				@media (max-width: 1100px) { .hq-wrap { grid-template-columns: 1fr; } }
				.hq-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; margin-bottom: 14px; }
				.hq-tile { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 10px; padding: 10px 12px; cursor: default; }
				.hq-tile.link { cursor: pointer; }
				.hq-tile .v { font-size: 22px; font-weight: 600; color: var(--heading-color, var(--text-color)); line-height: 1.2; }
				.hq-tile .l { font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: .04em; }
				.hq-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 12px; padding: 10px; }
				.hq-canvas svg { width: 100%; height: auto; display: block; }
				.hq-node rect { fill: var(--fg-color, var(--card-bg)); stroke: var(--border-color); stroke-width: 1.2; transition: stroke .2s, fill .2s; }
				.hq-node .t1 { font-size: 13px; font-weight: 600; fill: var(--text-color); }
				.hq-node .t2 { font-size: 10.5px; fill: var(--text-muted); }
				.hq-node .t3 { font-size: 10.5px; fill: var(--text-muted); }
				.hq-node .dot { fill: var(--gray-400, #bbb); }
				.hq-node.is-running rect { stroke: var(--primary); stroke-width: 2.4; fill: var(--control-bg, var(--card-bg)); }
				.hq-node.is-running .dot { fill: var(--primary); animation: hqpulse 1s infinite; }
				.hq-node.is-done .dot { fill: var(--green-500, #2e9e5b); }
				.hq-node.is-error .dot { fill: var(--red-500, #e03636); }
				.hq-node.is-disabled { opacity: .38; }
				@keyframes hqpulse { 0%,100% { opacity: 1 } 50% { opacity: .25 } }
				.hq-tool rect { fill: var(--control-bg, var(--card-bg)); stroke: var(--border-color); }
				.hq-tool text { font-size: 11px; fill: var(--text-muted); font-family: var(--font-stack-monospace, monospace); }
				.hq-tool.is-active rect { stroke: var(--primary); stroke-width: 2; }
				.hq-tool.is-active text { fill: var(--text-color); }
				.hq-edge { stroke: var(--border-color); stroke-width: 1; fill: none; opacity: .55; }
				.hq-edge.is-active { stroke: var(--primary); stroke-width: 2; opacity: 1; }
				.hq-flow { stroke: var(--text-muted); stroke-width: 1.4; fill: none; marker-end: url(#hq-arrow); opacity: .7; }
				.hq-side h6 { margin: 4px 0 8px; font-size: 12px; color: var(--text-muted); text-transform: uppercase; letter-spacing: .04em; }
				.hq-replay-status { font-size: 12px; color: var(--text-muted); min-height: 18px; margin-bottom: 6px; }
				.hq-feed { max-height: 640px; overflow-y: auto; font-size: 12px; }
				.hq-feed .row { padding: 6px 2px; border-bottom: 1px dashed var(--border-color); }
				.hq-feed .row b { color: var(--text-color); }
				.hq-feed .row .m { color: var(--text-muted); word-break: break-word; }
				.hq-feed .row.err b { color: var(--red-500, #e03636); }
				.hq-runs { font-size: 12px; margin-top: 14px; }
				.hq-runs .r { display: flex; justify-content: space-between; padding: 4px 0; border-bottom: 1px solid var(--border-color); cursor: pointer; }
			</style>
			<div class="hq-stats"></div>
			<div class="hq-wrap">
				<div class="hq-card hq-canvas"></div>
				<div class="hq-card hq-side">
					<div class="hq-replay-status"></div>
					<h6>${__("Activity")}</h6>
					<div class="hq-feed"></div>
					<div class="hq-runs"></div>
				</div>
			</div>
		`);
		this.$stats = $(this.page.body).find(".hq-stats");
		this.$canvas = $(this.page.body).find(".hq-canvas");
		this.$feed = $(this.page.body).find(".hq-feed");
		this.$status = $(this.page.body).find(".hq-replay-status");
		this.$runs = $(this.page.body).find(".hq-runs");
	}

	refresh() {
		return frappe.call("savyant_hq.api.get_map_data").then((r) => {
			this.data = r.message;
			this.render_stats();
			if (!this.replaying) this.render_map();
			this.render_runs();
		});
	}

	run_now() {
		frappe.call({ method: "savyant_hq.api.run_now", type: "POST" }).then((r) => {
			frappe.show_alert({ message: __("Run {0} started", [r.message]), indicator: "green" });
			this.refresh();
		});
	}

	// ------------------------------------------------------------ rendering

	render_stats() {
		const s = this.data.stats || {};
		const tiles = [
			[__("Found (24h)"), s.companies_found || 0],
			[__("Verified (total)"), s.verified_total || 0],
			[__("Waiting approval"), s.drafts_pending_approval || 0, "approval"],
			[__("Sent (24h)"), s.emails_sent_in_period || 0],
			[__("Replies (24h)"), (s.replies_in_period || []).length],
			[__("Spent today"), "$" + (s.spent_today_usd || 0).toFixed(2)],
			[__("Mode"), s.dry_run ? __("Dry run") : __("Live")],
		];
		this.$stats.html(
			tiles
				.map(
					([l, v, link]) =>
						`<div class="hq-tile ${link ? "link" : ""}" data-link="${link || ""}"><div class="v">${frappe.utils.escape_html(String(v))}</div><div class="l">${l}</div></div>`
				)
				.join("")
		);
		this.$stats.find('[data-link="approval"]').on("click", () => frappe.set_route("List", "HQ Outreach Draft", { status: "Pending Approval" }));
	}

	agent_pos(i) {
		const row = Math.floor(i / HQ_BOX.cols);
		let col = i % HQ_BOX.cols;
		if (row % 2 === 1) col = HQ_BOX.cols - 1 - col; // snake layout follows the pipeline
		return { x: HQ_BOX.x0 + col * HQ_BOX.gapX, y: HQ_BOX.y0 + row * HQ_BOX.gapY };
	}

	render_map() {
		const esc = frappe.utils.escape_html;
		const agents = this.data.agents || [];
		const tools = this.data.tools || [];
		this.pos = {};
		this.tool_pos = {};
		agents.forEach((a, i) => (this.pos[a.name] = this.agent_pos(i)));
		tools.forEach((t, i) => (this.tool_pos[t] = { x: HQ_TOOL.x, y: HQ_TOOL.y0 + i * HQ_TOOL.gap }));

		const rows = Math.ceil(agents.length / HQ_BOX.cols) || 1;
		const height = Math.max(HQ_BOX.y0 + rows * HQ_BOX.gapY, HQ_TOOL.y0 + tools.length * HQ_TOOL.gap + 10);

		let edges = "";
		agents.forEach((a) => {
			const p = this.pos[a.name];
			(a.tool_list || []).forEach((t) => {
				const tp = this.tool_pos[t];
				if (!tp) return;
				const x1 = p.x + HQ_BOX.w, y1 = p.y + HQ_BOX.h / 2, x2 = tp.x, y2 = tp.y + HQ_TOOL.h / 2;
				const mx = (x1 + x2) / 2;
				edges += `<path class="hq-edge" data-agent="${esc(a.name)}" data-tool="${esc(t)}" d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}"/>`;
			});
		});

		let flow = "";
		for (let i = 0; i < agents.length - 1; i++) {
			const a = this.pos[agents[i].name], b = this.pos[agents[i + 1].name];
			if (a.y === b.y) {
				const leftToRight = b.x > a.x;
				const x1 = leftToRight ? a.x + HQ_BOX.w : a.x, x2 = leftToRight ? b.x - 4 : b.x + HQ_BOX.w + 4;
				flow += `<path class="hq-flow" d="M${x1},${a.y + HQ_BOX.h / 2} L${x2},${b.y + HQ_BOX.h / 2}"/>`;
			} else {
				const x = a.x + HQ_BOX.w / 2;
				flow += `<path class="hq-flow" d="M${x},${a.y + HQ_BOX.h} L${x},${b.y - 4}"/>`;
			}
		}

		const nodes = agents
			.map((a) => {
				const p = this.pos[a.name];
				const t = a.today || {};
				const desc = (a.description || "").length > 30 ? a.description.slice(0, 29) + "…" : a.description || "";
				const cls = ["hq-node", a.enabled ? "" : "is-disabled", t.Running ? "is-running" : "", t.Failed ? "is-error" : t.Completed ? "is-done" : ""].join(" ");
				return `<g class="${cls}" data-agent="${esc(a.name)}" transform="translate(${p.x},${p.y})">
					<title>${esc(a.description || "")}</title>
					<rect rx="10" width="${HQ_BOX.w}" height="${HQ_BOX.h}"/>
					<circle class="dot" cx="${HQ_BOX.w - 14}" cy="14" r="5"/>
					<text class="t1" x="12" y="21">${a.sequence || ""}. ${esc(a.agent_name)}</text>
					<text class="t2" x="12" y="38">${esc(desc)}</text>
					<text class="t3" x="12" y="55">${a.agent_type === "Rule" ? __("rule") : esc(a.model_tier || "")} · ${__("today")} ✓${t.Completed || 0} ✗${t.Failed || 0}</text>
				</g>`;
			})
			.join("");

		const toolNodes = tools
			.map((t) => {
				const p = this.tool_pos[t];
				return `<g class="hq-tool" data-tool="${esc(t)}" transform="translate(${p.x},${p.y})"><rect rx="6" width="${HQ_TOOL.w}" height="${HQ_TOOL.h}"/><text x="10" y="16">${esc(t)}</text></g>`;
			})
			.join("");

		this.$canvas.html(`
			<svg viewBox="0 0 1000 ${height}" style="color:var(--text-muted)" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${__("Agent map")}">
				<defs><marker id="hq-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="currentColor" opacity=".6"/></marker></defs>
				<text x="${HQ_BOX.x0}" y="16" style="font-size:11px;fill:var(--text-muted)">${__("AGENTS (pipeline order)")}</text>
				<text x="${HQ_TOOL.x}" y="10" style="font-size:11px;fill:var(--text-muted)">${__("TOOLS")}</text>
				${edges}${flow}${nodes}${toolNodes}
			</svg>`);
		this.$canvas.find(".hq-node").on("click", (e) => frappe.set_route("Form", "HQ Agent", $(e.currentTarget).attr("data-agent")));
	}

	render_runs() {
		const runs = this.data.runs || [];
		if (!runs.length) {
			this.$runs.html(`<h6>${__("Runs")}</h6><div class="text-muted">${__("No runs yet. Click Run Now.")}</div>`);
			return;
		}
		this.$runs.html(
			`<h6>${__("Recent runs (click to replay)")}</h6>` +
				runs
					.map(
						(r) =>
							`<div class="r" data-run="${r.name}"><span>${r.name} · ${frappe.utils.escape_html(r.status)}</span><span class="text-muted">${r.started_on ? frappe.datetime.prettyDate(r.started_on) : ""}</span></div>`
					)
					.join("")
		);
		this.$runs.find(".r").on("click", (e) => {
			this.run_field.set_value($(e.currentTarget).attr("data-run"));
			this.replay($(e.currentTarget).attr("data-run"));
		});
	}

	// ------------------------------------------------------------ live events

	bind_realtime() {
		frappe.realtime.on("hq_agent_event", (d) => {
			if (this.replaying || !this.data) return;
			this.apply_event(d, true);
			if (d.type === "run" && d.status !== "Running") this.refresh();
		});
	}

	node(agent) {
		return this.$canvas.find(`.hq-node[data-agent="${CSS.escape(agent || "")}"]`);
	}

	set_state(agent, state) {
		const $n = this.node(agent);
		if (!$n.length) return;
		$n.removeClass("is-running is-done is-error");
		if (state) $n.addClass("is-" + state);
	}

	flash_tool(agent, tool) {
		const $t = this.$canvas.find(`.hq-tool[data-tool="${CSS.escape(tool)}"]`);
		const $e = this.$canvas.find(`.hq-edge[data-agent="${CSS.escape(agent || "")}"][data-tool="${CSS.escape(tool)}"]`);
		$t.addClass("is-active");
		$e.addClass("is-active");
		const key = agent + "|" + tool;
		clearTimeout(this.timers[key]);
		this.timers[key] = setTimeout(() => {
			$t.removeClass("is-active");
			$e.removeClass("is-active");
		}, 1400);
	}

	apply_event(d, live) {
		if (d.type === "task") {
			this.set_state(d.agent, d.status === "Running" ? "running" : d.status === "Failed" ? "error" : "done");
		} else if (d.type === "stage") {
			this.set_state(d.agent, "running");
		} else if (d.type === "log") {
			if (d.agent && d.step_type !== "Info") this.set_state(d.agent, d.step_type === "Error" ? "error" : "running");
			if (d.step_type === "Info" && /^Task (Completed|Skipped)/.test(d.snippet || "")) this.set_state(d.agent, "done");
			if (d.step_type === "Info" && /^Task Failed/.test(d.snippet || "")) this.set_state(d.agent, "error");
			if (d.tool_name && d.step_type === "Tool Call") this.flash_tool(d.agent, d.tool_name);
			this.add_feed(d, live);
		}
	}

	add_feed(d, live) {
		const esc = frappe.utils.escape_html;
		const when = d.ts ? frappe.datetime.str_to_user(d.ts).split(" ").pop() : "";
		const label = d.step_type + (d.tool_name ? " · " + d.tool_name : "");
		const html = `<div class="row ${d.step_type === "Error" ? "err" : ""}"><b>${esc(d.agent || "HQ")}</b> <span class="text-muted">${esc(label)} ${when}</span><div class="m">${esc((d.snippet || "").slice(0, 200))}</div></div>`;
		this.$feed.prepend(html);
		const rows = this.$feed.children();
		if (rows.length > 120) rows.slice(120).remove();
	}

	// ------------------------------------------------------------ replay

	stop_replay() {
		this.replay_token++;
		this.replaying = false;
		this.$status.text("");
		this.refresh();
	}

	replay(run) {
		run = run || this.run_field.get_value() || ((this.data && this.data.runs[0]) || {}).name;
		if (!run) {
			frappe.msgprint(__("No run to replay yet."));
			return;
		}
		frappe.call("savyant_hq.api.get_run_logs", { run }).then((r) => {
			const logs = r.message || [];
			if (!logs.length) {
				frappe.msgprint(__("This run has no recorded steps."));
				return;
			}
			const token = ++this.replay_token;
			this.replaying = true;
			this.render_map();
			this.$canvas.find(".hq-node").removeClass("is-running is-done is-error");
			this.$feed.empty();

			const times = logs.map((l) => frappe.datetime.str_to_obj(l.creation).getTime());
			const total = Math.max(1, times[times.length - 1] - times[0]);
			const factor = 60000 / total; // squeeze the whole run into about one minute
			let i = 0;
			const step = () => {
				if (token !== this.replay_token) return;
				if (i >= logs.length) {
					this.replaying = false;
					this.$status.text(__("Replay of {0} finished", [run]));
					return;
				}
				const l = logs[i];
				this.apply_event({ type: "log", agent: l.agent, step_type: l.step_type, tool_name: l.tool_name, snippet: l.content, ts: l.creation }, false);
				this.$status.text(__("Replaying {0} · {1} · step {2}/{3}", [run, frappe.datetime.str_to_user(l.creation), i + 1, logs.length]));
				const next = i + 1 < logs.length ? (times[i + 1] - times[i]) * factor : 0;
				i++;
				setTimeout(step, Math.min(1500, Math.max(35, next)));
			};
			step();
		});
	}
}
