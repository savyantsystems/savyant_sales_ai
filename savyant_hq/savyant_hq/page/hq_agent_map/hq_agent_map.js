// Savyant HQ: AI Agent Map - the five-agent workflow, live status, and a sped-up replay of any run.

frappe.pages["hq-agent-map"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("AI Agent Map"), single_column: true });
	wrapper.hq_map = new HQAgentMap(page);
};
frappe.pages["hq-agent-map"].on_page_show = (wrapper) => wrapper.hq_map && wrapper.hq_map.refresh();

const HQ_STATUS = { Idle: "", Running: "run", Completed: "good", Failed: "bad", Waiting: "warn", "Requires Review": "warn", "Setup needed": "warn" };

class HQAgentMap {
	constructor(page) {
		this.page = page;
		this.data = null;
		this.replay_token = 0;
		this.replaying = false;
		if (frappe.user.has_role(["HQ Administrator", "System Manager"])) {
			page.set_primary_action(__("Run Now"), () => window.hq_run_dialog(() => this.refresh()), "play");
		}
		page.add_inner_button(__("Replay Run"), () => this.replay());
		page.add_inner_button(__("Stop Replay"), () => this.stop_replay());
		page.add_inner_button(__("Office (3D)"), () => frappe.set_route("hq-office"));
		this.run_field = page.add_field({ fieldname: "run", label: __("Run to replay"), fieldtype: "Link", options: "HQ Run" });

		this.$body = $(`<div class="hq-page">
			<style>
				.hq-flow { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 26px; }
				@media (max-width: 1100px) { .hq-flow { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
				@media (max-width: 640px) { .hq-flow { grid-template-columns: 1fr; } }
				.hq-agent { position: relative; background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 12px; padding: 12px; cursor: pointer; transition: border-color .2s, box-shadow .2s; }
				.hq-agent:hover { border-color: var(--primary); }
				.hq-agent.is-running { border-color: var(--hq-s1); box-shadow: 0 0 0 2px color-mix(in srgb, var(--hq-s1) 30%, transparent); }
				.hq-agent.is-error { border-color: var(--hq-bad); }
				.hq-agent.is-disabled { opacity: .45; }
				.hq-flow > .hq-agent:not(:last-child)::after { content: "→"; position: absolute; right: -20px; top: 40%; color: var(--text-muted); font-size: 16px; }
				@media (max-width: 1100px) { .hq-flow > .hq-agent::after { display: none; } }
				.hq-agent .code { font-size: 11px; color: var(--text-muted); letter-spacing: .05em; }
				.hq-agent .nm { font-weight: 600; font-size: 14px; margin: 2px 0; }
				.hq-agent .rl { font-size: 11.5px; color: var(--text-muted); min-height: 30px; }
				.hq-agent .ln { display: flex; justify-content: space-between; font-size: 11.5px; padding-top: 4px; color: var(--text-muted); gap: 6px; }
				.hq-agent .ln b { color: var(--text-color); font-weight: 500; text-align: right; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
				.hq-agent .err { font-size: 11px; color: var(--hq-bad); margin-top: 6px; max-height: 32px; overflow: hidden; }
				.hq-aux { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
				@media (max-width: 900px) { .hq-aux { grid-template-columns: 1fr; } }
				.hq-feed-small { max-height: 520px; overflow-y: auto; font-size: 12px; }
				.hq-feed-small .r { padding: 6px 2px; border-bottom: 1px dashed var(--border-color); }
				.hq-feed-small .r.err b { color: var(--hq-bad); }
				.hq-runs .r { display: flex; justify-content: space-between; padding: 5px 0; border-bottom: 1px solid var(--border-color); cursor: pointer; font-size: 12px; }
			</style>
			<div class="hq-tiles"></div>
			<div class="hq-card" style="margin-bottom:14px"><h6>${__("Core workflow (orchestrated by Agent 5)")}</h6><div class="hq-flow"></div></div>
			<div class="hq-card" style="margin-bottom:14px"><h6>${__("Auxiliary agents")}</h6><div class="hq-aux"></div></div>
			<div class="hq-grid cols-2">
				<div class="hq-card"><h6>${__("Activity")} <span class="replay-status" style="float:right;text-transform:none;letter-spacing:0;font-weight:400"></span></h6><div class="hq-feed-small"></div></div>
				<div class="hq-card hq-runs"><h6>${__("Recent runs (click to replay)")}</h6><div class="runs"></div></div>
			</div>
		</div>`).appendTo(page.body);
		frappe.realtime.on("hq_agent_event", (d) => {
			if (this.replaying || !this.data) return;
			this.apply_event(d);
			if (d.type === "run" || (d.type === "task" && d.status !== "Running")) this.refresh_soon();
		});
		this.refresh();
	}

	refresh_soon() {
		clearTimeout(this._t);
		this._t = setTimeout(() => this.refresh(), 2500);
	}

	refresh() {
		return frappe.call("savyant_hq.api.get_map_data").then((r) => {
			this.data = r.message;
			this.render_stats();
			if (!this.replaying) this.render_agents();
			this.render_runs();
		});
	}

	render_stats() {
		const s = this.data.stats, f = s.funnel;
		const tiles = [
			[f.Discovered, __("Discovered today")],
			[`${s.qualified_today} / ${s.daily_target}`, __("Qualified vs target")],
			[s.hot, __("Hot leads")],
			[s.in_review, __("Drafts in agent review")],
			[s.pending_approval, __("Waiting human approval"), "hq-outreach"],
			["$" + Number(s.spent_today || 0).toFixed(2), __("AI spend today")],
			[this.data.engine.mode === "simulation" ? __("Simulation") : this.data.engine.provider, __("AI engine") + (s.dry_run ? " · " + __("dry run") : "")],
		];
		this.$body.find(".hq-tiles").html(
			tiles.map(([v, l, route]) => `<div class="hq-tile ${route ? "link" : ""}" data-route="${route || ""}"><div class="v">${frappe.utils.escape_html(String(v))}</div><div class="l">${l}</div></div>`).join("")
		);
		this.$body.find(".hq-tile.link").on("click", (e) => frappe.set_route(e.currentTarget.dataset.route));
	}

	card(a) {
		const esc = frappe.utils.escape_html, t = a.today || {};
		const done = t.Completed || 0, failed = t.Failed || 0, running = t.Running || 0;
		return `<div class="hq-agent ${a.enabled ? "" : "is-disabled"} ${a.status === "Running" ? "is-running" : ""} ${a.status === "Failed" ? "is-error" : ""}" data-agent="${esc(a.name)}" title="${esc(a.description || "")}\n${__("Tools")}: ${esc((a.tool_list || []).join(", "))}">
			<div class="code">${esc(a.agent_code || "")}</div>
			<div class="nm">${esc(a.agent_name)}</div>
			<div class="rl">${esc(a.agent_role || "")}</div>
			<div class="ln"><span class="hq-pill ${HQ_STATUS[a.status] || ""} st"><i></i><span class="stt">${__(a.enabled ? a.status : "Disabled")}</span></span></div>
			<div class="ln"><span>${__("Current task")}</span><b class="cur">${esc(a.current_task || "-")}</b></div>
			<div class="ln"><span>${__("Today")}</span><b>✓ ${done} · ✗ ${failed}${t.Blocked ? " · ⚠ " + t.Blocked : ""}${running ? " · ▶ " + running : ""}</b></div>
			<div class="ln"><span>${__("Waiting items")}</span><b>${a.waiting_items || 0}</b></div>
			<div class="ln"><span>${__("Last run")}</span><b>${a.last_execution ? frappe.datetime.prettyDate(a.last_execution) : "-"}</b></div>
			<div class="ln"><span>${__("Tokens today")}</span><b>${format_number(a.tokens_today || 0, null, 0)}</b></div>
			<div class="ln"><span>${__("Model (last task)")}</span><b>${esc(a.last_model || "-")}</b></div>
			${a.last_error ? `<div class="err">${esc(a.last_error.split("\n").filter(Boolean).pop() || "")}</div>` : ""}
		</div>`;
	}

	render_agents() {
		const agents = this.data.agents || [];
		this.$body.find(".hq-flow").html(agents.filter((a) => a.agent_class === "Primary").map((a) => this.card(a)).join(""));
		this.$body.find(".hq-aux").html(agents.filter((a) => a.agent_class === "Auxiliary").map((a) => this.card(a)).join("") || `<div class="text-muted small">-</div>`);
		this.$body.find(".hq-agent").on("click", (e) => frappe.set_route("List", "HQ Agent Task", { agent: e.currentTarget.dataset.agent }));
	}

	render_runs() {
		const runs = this.data.runs || [], esc = frappe.utils.escape_html;
		const $r = this.$body.find(".runs");
		if (!runs.length) {
			$r.html(`<div class="text-muted small">${__("No runs yet.")}</div>`);
			return;
		}
		$r.html(
			runs
				.map((r) => `<div class="r" data-run="${r.name}"><span>${r.name} · ${esc(r.status)} · ${__("qualified")} ${r.total_qualified || 0}</span><span class="text-muted">${r.started_on ? frappe.datetime.prettyDate(r.started_on) : ""}</span></div>`)
				.join("")
		);
		$r.find(".r").on("click", (e) => {
			this.run_field.set_value(e.currentTarget.dataset.run);
			this.replay(e.currentTarget.dataset.run);
		});
	}

	node(agent) {
		return this.$body.find(`.hq-agent[data-agent="${CSS.escape(agent || "")}"]`);
	}

	set_state(agent, state, text) {
		const $n = this.node(agent);
		if (!$n.length) return;
		const map = { running: ["Running", "run"], done: ["Completed", "good"], error: ["Failed", "bad"], idle: ["Idle", ""] };
		const [label, cls] = map[state] || map.idle;
		$n.toggleClass("is-running", state === "running").toggleClass("is-error", state === "error");
		$n.find(".st").attr("class", `hq-pill st ${cls}`).find(".stt").text(__(label));
		if (text !== undefined) $n.find(".cur").text(text || "-");
	}

	apply_event(d) {
		if (d.type === "task") {
			this.set_state(d.agent, d.status === "Running" ? "running" : d.status === "Failed" ? "error" : "done", d.status === "Running" ? d.prospect || "" : "");
		} else if (d.type === "log" && d.agent) {
			if (d.step_type === "Tool Call") this.set_state(d.agent, "running", d.tool_name);
			else if (d.step_type === "Error") this.set_state(d.agent, "error");
			if (["Milestone", "Error", "Budget", "Tool Call"].includes(d.step_type)) this.add_feed(d);
		}
	}

	add_feed(d) {
		const esc = frappe.utils.escape_html;
		const label = d.step_type + (d.tool_name ? " · " + d.tool_name : "");
		const $f = this.$body.find(".hq-feed-small");
		$f.prepend(`<div class="r ${d.step_type === "Error" ? "err" : ""}"><b>${esc(d.agent || "HQ")}</b> <span class="text-muted">${esc(label)}</span><div>${esc((d.snippet || "").slice(0, 220))}</div></div>`);
		$f.children().slice(150).remove();
	}

	stop_replay() {
		this.replay_token++;
		this.replaying = false;
		this.$body.find(".replay-status").text("");
		this.refresh();
	}

	replay(run) {
		run = run || this.run_field.get_value() || ((this.data && this.data.runs[0]) || {}).name;
		if (!run) return frappe.msgprint(__("No run to replay yet."));
		frappe.call("savyant_hq.api.get_run_logs", { run }).then((r) => {
			const logs = r.message || [];
			if (!logs.length) return frappe.msgprint(__("This run has no recorded steps."));
			const token = ++this.replay_token;
			this.replaying = true;
			this.render_agents();
			this.$body.find(".hq-agent").each((_, el) => this.set_state(el.dataset.agent, "idle", ""));
			this.$body.find(".hq-feed-small").empty();
			const times = logs.map((l) => frappe.datetime.str_to_obj(l.creation).getTime());
			const factor = 60000 / Math.max(1, times[times.length - 1] - times[0]);
			let i = 0;
			const step = () => {
				if (token !== this.replay_token) return;
				if (i >= logs.length) {
					this.replaying = false;
					this.$body.find(".replay-status").text(__("Replay of {0} finished", [run]));
					return;
				}
				const l = logs[i];
				if (l.agent) {
					if (/^Task Completed|^Task Skipped/.test(l.content || "")) this.set_state(l.agent, "done");
					else if (/^Task Failed/.test(l.content || "") || l.step_type === "Error") this.set_state(l.agent, "error");
					else this.set_state(l.agent, "running", l.tool_name || "");
				}
				if (["Milestone", "Error", "Budget", "Tool Call"].includes(l.step_type)) this.add_feed({ agent: l.agent, step_type: l.step_type, tool_name: l.tool_name, snippet: l.content });
				this.$body.find(".replay-status").text(__("Replaying {0} · step {1}/{2} · sped up", [run, i + 1, logs.length]));
				const gap = i + 1 < logs.length ? (times[i + 1] - times[i]) * factor : 0;
				i++;
				setTimeout(step, Math.min(1500, Math.max(35, gap)));
			};
			step();
		});
	}
}
