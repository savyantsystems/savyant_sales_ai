// Savyant HQ: 3D office floor, 18.0 m x 12.9 m (about 2,500 sq ft), laid out on a regular grid.
// A central walkway runs from the entrance to the corridor; the sales and development bays sit either side of it,
// and the CEO office, CTO office, HR team and pantry line the back corridor. The AI sales agents sit in the sales bay.
// Views: 3D, plan, a guided eye-level visit (or free walk), and a list. A side panel shows who is doing what.

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

const esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));
const hex = (n) => "#" + n.toString(16).padStart(6, "0");
const SQFT = 10.7639;
const EYE = 1.6;

const STATE_COLOR = { working: 0x2a78d6, needs: 0xd08a12, failed: 0xd1393a, idle: 0x8a8f98 };
const TOOL_LABEL = {
	fetch_url: "Reading company website",
	web_search: "Searching the web",
	search_web: "Searching the web",
	uk_company_search: "Searching Companies House",
	uk_company_profile: "Reading Companies House profile",
	global_company_search: "Searching company registries",
	check_duplicate: "Checking for duplicates",
	get_prospect: "Reading lead file",
	get_draft_for_review: "Reading draft for review",
	submit_result: "Submitting result",
	get_outreach_history: "Checking outreach history",
	create_outreach_draft: "Writing a draft",
	classify_reply: "Classifying a reply",
};

const THEMES = {
	light: {
		bg: 0xe9ebee, carpet: "#cdd0d5", carpetLine: "#c4c7cc", wood: "#c49a6c", woodDark: "#93693f", tile: "#e7e4de", tileLine: "#d3cfc7",
		stone: "#dcd9d2", wall: 0xf3f2ee, wallCap: 0x3b3f45, desk: "#ece6dc", metal: 0x2b2e33, chrome: 0xb9bdc4, fabric: 0x8d939b,
		chair: 0x26292e, sofa: 0x5d6673, glass: 0xd8e6f2, env: 0.8, sun: 1.4, hemi: 0.85,
	},
	dark: {
		bg: 0x15171b, carpet: "#3b3e44", carpetLine: "#35383d", wood: "#6e5236", woodDark: "#523b25", tile: "#4a4844", tileLine: "#3f3d3a",
		stone: "#44423e", wall: 0x2e3136, wallCap: 0x111316, desk: "#7a7266", metal: 0x1a1c1f, chrome: 0x7d828a, fabric: 0x4c5159,
		chair: 0x15171a, sofa: 0x3a414b, glass: 0x5a7288, env: 0.3, sun: 0.9, hemi: 0.45,
	},
};

// ---------------------------------------------------------------- floor plan (metres; x east, z towards the entrance)
const PLAN = { x1: -9.0, x2: 9.0, z1: -6.45, z2: 6.45 };
const BACK = { z1: -6.45, z2: -2.25 }; // office row
const BAY = { z1: -0.75, z2: 3.75 }; // team bays
const CORRIDOR_Z = -1.5;
const SPINE_X = -1.2; // the walkway from the entrance to the corridor
const SOUTH_LANE_Z = 3.45;
const ROOMS = [
	{ key: "entrance", name: "Entrance & Reception", x1: -9.0, x2: 6.6, z1: 3.75, z2: 6.45, info: "Glass entrance, reception desk and waiting area." },
	{ key: "sales", name: "Sales Team", x1: -9.0, x2: -1.8, z1: BAY.z1, z2: BAY.z2, info: "The AI sales team: five core agents and three auxiliary agents. The wall display shows today's pipeline." },
	{ key: "dev", name: "Development Team", x1: -0.6, x2: 6.6, z1: BAY.z1, z2: BAY.z2, info: "Eight development workstations." },
	{ key: "ceo", name: "CEO Office", x1: -9.0, x2: -4.2, z1: BACK.z1, z2: BACK.z2, info: "Executive desk, visitor seating, sofa and library." },
	{ key: "cto", name: "CTO Office", x1: -4.2, x2: 0.0, z1: BACK.z1, z2: BACK.z2, info: "Desk, whiteboard and a small meeting table." },
	{ key: "hr", name: "HR Team", x1: 0.0, x2: 4.2, z1: BACK.z1, z2: BACK.z2, info: "Two HR desks, files and a meeting table." },
	{ key: "pantry", name: "Pantry", x1: 4.2, x2: 9.0, z1: BACK.z1, z2: BACK.z2, info: "Kitchen counter, coffee and a dining table. After office hours idle agents take their break here." },
	{ key: "toilet", name: "Toilets", x1: 6.6, x2: 9.0, z1: 1.65, z2: 6.45, info: "Two cubicles, each with a WC and a wash basin." },
];
const DOORS = { ceo: [-5.4, -4.5], cto: [-1.2, -0.3], hr: [3.0, 3.9], pantry: [5.8, 7.4] };

function cluster(cx, cz, team) {
	return [cx - 0.7, cx + 0.7].flatMap((x) => [
		{ team, x, z: cz - 0.4, face: Math.PI }, // north row, looks south at the divider
		{ team, x, z: cz + 0.4, face: 0 }, // south row, looks north
	]);
}
const BAY_Z = (BAY.z1 + BAY.z2) / 2;
const DESKS = [...cluster(-7.2, BAY_Z, "sales"), ...cluster(-3.6, BAY_Z, "sales"), ...cluster(1.2, BAY_Z, "dev"), ...cluster(4.8, BAY_Z, "dev")];
for (const d of DESKS) {
	const dir = d.face === 0 ? 1 : -1;
	d.seat = new THREE.Vector3(d.x, 0, d.z + dir * 0.9);
	d.back = new THREE.Vector3(d.x, 0, d.z + dir * 1.55);
	d.exit = d.face === 0 ? [[d.x, SOUTH_LANE_Z], [SPINE_X, SOUTH_LANE_Z], [SPINE_X, CORRIDOR_Z]] : [[d.x, CORRIDOR_Z]];
}
const SALES_DESKS = DESKS.filter((d) => d.team === "sales").sort((a, b) => a.x - b.x || a.face - b.face);
const PANTRY = { x: 6.6, z: -3.9 };
const PANTRY_DOOR = [[6.6, CORRIDOR_Z], [6.6, -2.75]];
const PANTRY_SPOTS = [
	{ x: 5.85, z: -3.9, rot: -Math.PI / 2, seated: true, via: [[5.3, -2.9], [5.3, -3.9]] },
	{ x: 7.35, z: -3.9, rot: Math.PI / 2, seated: true, via: [[7.9, -2.9], [7.9, -3.9]] },
	{ x: 6.6, z: -3.15, rot: 0, seated: true, via: [] },
	{ x: 6.6, z: -4.65, rot: Math.PI, seated: true, via: [[5.3, -2.9], [5.3, -4.65]] },
	{ x: 5.4, z: -5.5, rot: 0, seated: false, via: [[5.0, -2.9], [5.0, -5.5]] },
	{ x: 7.6, z: -5.5, rot: 0, seated: false, via: [[8.0, -2.9], [8.0, -5.5]] },
	{ x: 8.4, z: -2.9, rot: Math.PI / 2, seated: false, via: [] },
	{ x: 4.9, z: -2.9, rot: -Math.PI / 2, seated: false, via: [] },
];
const CEO = { x: -6.6, z: -5.75, rot: Math.PI };
const HOME_CAM = { pos: new THREE.Vector3(11, 16.5, 17.5), target: new THREE.Vector3(0, 0, 0.3) };
const PLAN_CAM = { pos: new THREE.Vector3(0, 31, 0.4), target: new THREE.Vector3(0, 0, 0) };
const V = (p) => new THREE.Vector3(p[0], 0, p[1]);

// guided visit: eye-level route; nodes with `stop` pause and describe the room
const VISIT = [
	{ p: [SPINE_X, 8.4] },
	{ p: [SPINE_X, 7.3], stop: "entrance", look: [-4.0, 1.1, 4.8] },
	{ p: [SPINE_X, 2.6], stop: "sales", look: [-5.4, 1.0, BAY_Z] },
	{ p: [SPINE_X, 2.6], stop: "dev", look: [3.0, 1.0, BAY_Z] },
	{ p: [SPINE_X, CORRIDOR_Z] },
	{ p: [-4.95, CORRIDOR_Z], stop: "ceo", look: [-6.6, 1.0, -4.8] },
	{ p: [-0.75, CORRIDOR_Z], stop: "cto", look: [-2.1, 1.0, -4.8] },
	{ p: [3.45, CORRIDOR_Z], stop: "hr", look: [2.1, 1.0, -4.9] },
	{ p: [6.6, CORRIDOR_Z] },
	{ p: [6.6, -2.0], stop: "pantry", look: [6.6, 1.0, -4.6] },
	{ p: [6.6, CORRIDOR_Z] },
	{ p: [7.8, CORRIDOR_Z] },
	{ p: [7.8, 0.9], stop: "toilet", look: [6.9, 1.3, 3.4] },
];

const SHIRTS = [0x2f3e55, 0xf3f2ee, 0x9db3cc, 0x4a4d52, 0x6a7a5e, 0xbba98f, 0x7d5a6a, 0x3f5d6e, 0xc7d4c0, 0x8c4f4f];
const TROUSERS = [0x22252b, 0x353a42, 0x4b4033, 0x2b3340, 0x5a5f66];
const SKIN = [0x8d5a3b, 0xc68a5e, 0x6b4128, 0xe0ac85, 0xa86b45, 0xd9a07b];
const HAIR = [0x1c1410, 0x3b2516, 0x111111, 0x5a3a22, 0x6b6b6b, 0x8a5a2b];

function store_get(key, fallback) {
	try {
		const v = localStorage.getItem("hq_office_" + key);
		return v == null ? fallback : JSON.parse(v);
	} catch (e) {
		return fallback;
	}
}
function store_set(key, value) {
	try {
		localStorage.setItem("hq_office_" + key, JSON.stringify(value));
	} catch (e) {
		/* private mode */
	}
}
function hash(str) {
	let h = 0;
	for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) | 0;
	return Math.abs(h);
}
function room_at(x, z) {
	return ROOMS.find((r) => x >= r.x1 && x <= r.x2 && z >= r.z1 && z <= r.z2) || null;
}
function activity_from_log(d) {
	const tool = d.tool_name;
	if (d.step_type === "Error") return __("Ran into an error");
	if (d.step_type === "LLM") return __("Analysing");
	if ((d.step_type === "Tool Call" || d.step_type === "Tool Result") && tool) {
		let label = __(TOOL_LABEL[tool] || frappe.utils.to_title_case(tool.replace(/_/g, " ")));
		const host = /https?:\/\/(?:www\.)?([^/"'\s?]+)/.exec(d.snippet || d.content || "");
		if (host && tool === "fetch_url") label += " · " + host[1];
		return label;
	}
	const s = (d.snippet || d.content || "").replace(/\s+/g, " ").trim();
	return s.length > 48 ? s.slice(0, 47) + "…" : s;
}

// ---------------------------------------------------------------- procedural textures

function canvas_texture(w, h, draw) {
	const c = document.createElement("canvas");
	c.width = w;
	c.height = h;
	draw(c.getContext("2d"), w, h);
	const t = new THREE.CanvasTexture(c);
	t.colorSpace = THREE.SRGBColorSpace;
	t.anisotropy = 8;
	t.wrapS = t.wrapT = THREE.RepeatWrapping;
	return t;
}
function noise(g, w, h, n, a) {
	for (let i = 0; i < n; i++) {
		g.fillStyle = `rgba(${Math.random() < 0.5 ? "0,0,0" : "255,255,255"},${Math.random() * a})`;
		g.fillRect(Math.random() * w, Math.random() * h, 1.5, 1.5);
	}
}
function tile_texture(base, line, grain = 0.04) {
	return canvas_texture(256, 256, (g, w, h) => {
		g.fillStyle = base;
		g.fillRect(0, 0, w, h);
		noise(g, w, h, 2200, grain);
		g.strokeStyle = line;
		g.lineWidth = 3;
		g.strokeRect(1.5, 1.5, w - 3, h - 3);
	});
}
function wood_texture(base, dark) {
	return canvas_texture(512, 512, (g, w, h) => {
		g.fillStyle = base;
		g.fillRect(0, 0, w, h);
		for (let y = 0; y < h; y += 2) {
			g.strokeStyle = `rgba(0,0,0,${0.03 + Math.random() * 0.05})`;
			g.beginPath();
			g.moveTo(0, y + Math.sin(y * 0.05) * 2);
			g.bezierCurveTo(w * 0.3, y + Math.random() * 3, w * 0.6, y - Math.random() * 3, w, y + Math.sin(y * 0.07) * 2);
			g.stroke();
		}
		g.strokeStyle = dark;
		g.globalAlpha = 0.3;
		for (let y = 0; y < h; y += 64) {
			g.beginPath();
			g.moveTo(0, y);
			g.lineTo(w, y);
			g.stroke();
			const off = (y / 64) % 2 ? 128 : 300;
			g.beginPath();
			g.moveTo(off, y);
			g.lineTo(off, y + 64);
			g.stroke();
		}
	});
}
function screen_texture(state) {
	return canvas_texture(256, 160, (g, w, h) => {
		if (state === "off") {
			g.fillStyle = "#0b0d10";
			g.fillRect(0, 0, w, h);
			const grd = g.createLinearGradient(0, 0, w, h);
			grd.addColorStop(0, "rgba(255,255,255,0.07)");
			grd.addColorStop(0.5, "rgba(255,255,255,0)");
			g.fillStyle = grd;
			g.fillRect(0, 0, w, h);
			return;
		}
		if (state === "code") {
			g.fillStyle = "#1e1f24";
			g.fillRect(0, 0, w, h);
			const cols = ["#c678dd", "#61afef", "#98c379", "#e5c07b", "#abb2bf"];
			for (let i = 0; i < 12; i++) {
				g.fillStyle = cols[i % cols.length];
				g.fillRect(12 + (i % 3) * 14, 10 + i * 12, 40 + ((i * 53) % 150), 5);
			}
			return;
		}
		const accent = { working: "#2a78d6", needs: "#d08a12", failed: "#d1393a", idle: "#5d6470" }[state];
		g.fillStyle = "#f4f5f7";
		g.fillRect(0, 0, w, h);
		g.fillStyle = "#e3e6ea";
		g.fillRect(0, 0, 46, h);
		g.fillStyle = accent;
		g.fillRect(0, 0, w, 14);
		g.fillStyle = "#c9ced6";
		for (let i = 0; i < 6; i++) g.fillRect(8, 24 + i * 18, 30, 6);
		for (let i = 0; i < 7; i++) {
			g.fillStyle = i === 2 && state !== "idle" ? accent : "#d6dae0";
			g.fillRect(56, 24 + i * 18, 80 + ((i * 37) % 90), 7);
			g.fillStyle = "#e1e4e8";
			g.fillRect(200, 24 + i * 18, 40, 7);
		}
		if (state === "failed" || state === "needs") {
			g.fillStyle = accent;
			g.globalAlpha = 0.14;
			g.fillRect(52, 20, w - 58, 30);
		}
	});
}
function text_texture(text, { w = 1024, h = 128, font = "600 64px Inter, system-ui, sans-serif", color = "#1f2329", spacing = "10px" } = {}) {
	return canvas_texture(w, h, (g) => {
		g.clearRect(0, 0, w, h);
		g.fillStyle = color;
		g.font = font;
		if (g.letterSpacing !== undefined) g.letterSpacing = spacing;
		g.textAlign = "center";
		g.textBaseline = "middle";
		g.fillText(text, w / 2, h / 2);
	});
}

class HQOffice {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.data = null;
		this.people = {};
		this.replay_token = 0;
		this.replaying = false;
		this.names = store_get("names", true);
		this.room_labels = store_get("rooms", true);
		this.team_open = store_get("team", window.innerWidth > 1100);
		this.mode = "3d"; // 3d | top | visit | list
		this.cam_tween = null;
		this.clock = new THREE.Clock();
		this.floors = [];
		this.colliders = [];
		this.keys = {};

		this.page.set_primary_action(__("Run Now"), () => (window.hq_run_dialog ? window.hq_run_dialog(() => this.refresh()) : this.run_now()), "play");
		this.page.add_inner_button(__("Replay Run"), () => this.replay());
		this.page.add_inner_button(__("Stop Replay"), () => this.stop_replay());
		this.page.add_inner_button(__("Agent Map"), () => frappe.set_route("hq-agent-map"));
		this.run_field = this.page.add_field({ fieldname: "run", label: __("Run to replay"), fieldtype: "Link", options: "HQ Run" });

		this.make_layout();
		try {
			this.make_scene();
		} catch (e) {
			console.error("Savyant HQ office:", e);
			this.$canvas_host.html(`<div style="padding:80px 40px;text-align:center;color:var(--text-muted)">${__("The 3D office needs WebGL, which this browser has turned off. Turn on hardware acceleration in the browser settings, or use List view.")}</div>`);
			this.no_3d = true;
		}
		if (!this.no_3d) this.bind_events();
		this.refresh();
		if (!this.no_3d) this.animate();
		this.poll = setInterval(() => {
			const live = frappe.realtime && frappe.realtime.socket && frappe.realtime.socket.connected;
			const due = Date.now() - (this.last_refresh || 0) > (live ? 60000 : 10000);
			if (due && this.is_visible() && !this.replaying) this.refresh();
		}, 5000);
	}

	// ------------------------------------------------------------------ layout & top bar

	make_layout() {
		const area = (PLAN.x2 - PLAN.x1) * (PLAN.z2 - PLAN.z1);
		$(this.page.body).html(`
			<style>
				.hq3 { padding: 4px 0 24px; }
				.hq3-stage { position: relative; height: calc(100vh - 170px); min-height: 560px; border-radius: 12px; overflow: hidden; border: 1px solid var(--border-color); background: var(--card-bg); }
				.hq3-canvas { position: absolute; inset: 0; }
				.hq3-canvas canvas { display: block; width: 100%; height: 100%; touch-action: none; outline: none; }
				.hq3-top { position: absolute; top: 0; left: 0; right: 0; z-index: 7; display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 14px; align-items: center;
					padding: 10px 14px; background: color-mix(in srgb, var(--card-bg) 90%, transparent); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); border-bottom: 1px solid var(--border-color); }
				.hq3-title { display: flex; flex-direction: column; line-height: 1.3; min-width: 0; }
				.hq3-title b { font-size: 14px; color: var(--heading-color, var(--text-color)); display: flex; align-items: center; gap: 8px; }
				.hq3-title > span { font-size: 11.5px; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
				.hq3-rooms { display: flex; gap: 4px; overflow-x: auto; scrollbar-width: none; padding: 2px 0; }
				.hq3-rooms::-webkit-scrollbar { display: none; }
				.hq3-chip { flex: none; border: 1px solid var(--border-color); background: var(--card-bg); color: var(--text-color); border-radius: 999px; padding: 4px 11px; font-size: 12px; cursor: pointer; white-space: nowrap; }
				.hq3-chip:hover { border-color: var(--text-muted); }
				.hq3-chip.on { background: var(--text-color); color: var(--card-bg); border-color: var(--text-color); }
				.hq3-right { display: flex; align-items: center; gap: 8px; }
				.hq3-kpi { display: flex; flex-direction: column; align-items: flex-end; line-height: 1.15; padding: 0 10px 0 4px; border-right: 1px solid var(--border-color); }
				.hq3-kpi b { font-size: 14px; font-variant-numeric: tabular-nums; }
				.hq3-kpi span { font-size: 10.5px; color: var(--text-muted); }
				.hq3-seg { display: inline-flex; border: 1px solid var(--border-color); border-radius: 8px; overflow: hidden; }
				.hq3-seg button { border: 0; background: transparent; padding: 4px 10px; font-size: 12px; color: var(--text-muted); cursor: pointer; }
				.hq3-seg button.on { background: var(--control-bg); color: var(--text-color); font-weight: 600; }
				.hq3-icon { border: 1px solid var(--border-color); background: var(--card-bg); border-radius: 8px; padding: 4px 9px; font-size: 12px; cursor: pointer; color: var(--text-muted); }
				.hq3-icon.on { color: var(--text-color); border-color: var(--text-muted); }
				@media (max-width: 1600px) { .hq3-kpi { display: none; } }
				@media (max-width: 900px) { .hq3-top { grid-template-columns: 1fr; } }
				.hq3-labels { position: absolute; inset: 0; pointer-events: none; overflow: hidden; z-index: 2; }
				.hq3-l { position: absolute; left: 0; top: 0; will-change: transform; white-space: nowrap; }
				.hq3-tag { transform: translate(-50%, -100%); display: inline-flex; flex-direction: column; align-items: flex-start; gap: 1px;
					background: rgba(255,255,255,.95); color: #1f2329; border: 1px solid rgba(0,0,0,.08); border-radius: 6px; padding: 3px 8px;
					font-size: 11px; box-shadow: 0 1px 3px rgba(0,0,0,.12); max-width: 230px; }
				.hq3-tag .n { font-weight: 600; display: flex; align-items: center; gap: 6px; }
				.hq3-tag .n i { width: 7px; height: 7px; border-radius: 50%; display: inline-block; }
				.hq3-tag .a { color: #5b616b; font-size: 10.5px; overflow: hidden; text-overflow: ellipsis; max-width: 214px; }
				.hq3-tag.ceo { background: rgba(31,35,41,.92); color: #fff; border-color: transparent; }
				.hq3-room { transform: translate(-50%, -50%); text-align: center; color: #23272e; text-shadow: 0 0 3px rgba(255,255,255,.9), 0 0 1px rgba(255,255,255,.9); }
				.hq3-room b { display: block; font-size: 11px; letter-spacing: .1em; text-transform: uppercase; }
				.hq3-room span { font-size: 10.5px; opacity: .8; }
				[data-theme="dark"] .hq3-tag:not(.ceo) { background: rgba(32,35,40,.95); color: #e8eaed; border-color: rgba(255,255,255,.08); }
				[data-theme="dark"] .hq3-tag .a { color: #a5abb3; }
				[data-theme="dark"] .hq3-room { color: #e3e6ea; text-shadow: 0 0 3px rgba(0,0,0,.9); }
				.hq3-dot { width: 8px; height: 8px; border-radius: 50%; background: #1f8a4c; display: inline-block; flex: none; }
				.hq3-panel { position: absolute; z-index: 5; background: color-mix(in srgb, var(--card-bg) 95%, transparent); color: var(--text-color);
					border: 1px solid var(--border-color); border-radius: 10px; box-shadow: 0 4px 16px rgba(0,0,0,.08); font-size: 12.5px; }
				.hq3-team { top: 58px; right: 0; bottom: 0; width: 300px; overflow-y: auto; padding: 12px 14px; display: none; border-radius: 0; border-width: 0 0 0 1px; box-shadow: none; }
				.hq3-stage.side .hq3-canvas, .hq3-stage.side .hq3-labels { right: 300px; }
				.hq3-stage.side .hq3-visit { left: calc(50% - 150px); width: min(640px, calc(100% - 330px)); }
				.hq3-stage.side .hq3-pad { right: 314px; }
				.hq3-team h6 { margin: 0 0 8px; font-size: 11px; color: var(--text-muted); letter-spacing: .06em; text-transform: uppercase; }
				.hq3-team .room { margin-top: 12px; }
				.hq3-team .room > div:first-child { display: flex; justify-content: space-between; font-weight: 600; font-size: 12px; padding-bottom: 4px; border-bottom: 1px solid var(--border-color); cursor: pointer; }
				.hq3-team .room > div:first-child span { color: var(--text-muted); font-weight: 400; }
				.hq3-team .who { display: grid; grid-template-columns: 10px minmax(0,1fr); gap: 2px 8px; padding: 6px 2px; cursor: pointer; border-bottom: 1px dashed var(--border-color); }
				.hq3-team .who:hover { background: var(--control-bg); }
				.hq3-team .who i { width: 8px; height: 8px; border-radius: 50%; margin-top: 5px; }
				.hq3-team .who b { font-weight: 600; }
				.hq3-team .who .act { grid-column: 2; color: var(--text-muted); font-size: 11.5px; }
				.hq3-team .empty { color: var(--text-muted); font-size: 11.5px; padding: 5px 2px; }
				.hq3-card { top: 70px; left: 12px; width: 300px; padding: 14px; display: none; z-index: 6; }
				.hq3-card h5 { margin: 0 0 2px; font-size: 15px; }
				.hq3-card .muted { color: var(--text-muted); }
				.hq3-card .row-kv { display: flex; justify-content: space-between; gap: 10px; padding: 4px 0; border-bottom: 1px solid var(--border-color); }
				.hq3-card .acts { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
				.hq3-card .x { position: absolute; top: 8px; right: 10px; cursor: pointer; color: var(--text-muted); font-size: 16px; line-height: 1; }
				.hq3-visit { left: 50%; transform: translateX(-50%); bottom: 14px; width: min(640px, calc(100% - 28px)); padding: 12px 16px; display: none; z-index: 6; }
				.hq3-visit .hd { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; }
				.hq3-visit .hd b { font-size: 15px; }
				.hq3-visit .hd span { color: var(--text-muted); font-size: 11.5px; white-space: nowrap; }
				.hq3-visit .ds { color: var(--text-muted); margin: 3px 0 6px; }
				.hq3-visit .occ { display: flex; flex-wrap: wrap; gap: 4px 12px; max-height: 92px; overflow-y: auto; }
				.hq3-visit .occ div { display: flex; gap: 6px; align-items: baseline; font-size: 12px; }
				.hq3-visit .occ i { width: 7px; height: 7px; border-radius: 50%; flex: none; display: inline-block; }
				.hq3-visit .occ span { color: var(--text-muted); }
				.hq3-visit .ctl { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; align-items: center; }
				.hq3-visit .ctl .sp { flex: 1; }
				.hq3-visit kbd { font-size: 10.5px; padding: 1px 5px; border: 1px solid var(--border-color); border-radius: 4px; background: var(--control-bg); }
				.hq3-pad { position: absolute; right: 14px; bottom: 14px; z-index: 6; display: none; grid-template-columns: repeat(3, 38px); gap: 4px; }
				.hq3-pad button { height: 38px; border: 1px solid var(--border-color); background: var(--card-bg); border-radius: 8px; font-size: 15px; color: var(--text-color); }
				.hq3-pill { position: absolute; z-index: 4; display: flex; align-items: center; gap: 6px; background: var(--card-bg); color: var(--text-color);
					border: 1px solid var(--border-color); border-radius: 8px; padding: 4px 10px; font-size: 12px; }
				.hq3-legend { bottom: 12px; left: 12px; gap: 12px; }
				.hq3-state { display: inline-flex; align-items: center; gap: 6px; }
				.hq3-list { display: none; position: absolute; inset: 58px 0 0 0; overflow: auto; background: var(--card-bg); z-index: 4; padding: 10px 14px; }
				.hq3-list table { width: 100%; font-size: 13px; }
				.hq3-list td, .hq3-list th { padding: 8px 10px; border-bottom: 1px solid var(--border-color); vertical-align: top; }
				.hq3-list tr.r { cursor: pointer; }
				.hq3-list tr.r:hover { background: var(--subtle-fg, var(--control-bg)); }
				@media (max-width: 760px) { .hq3-team { display: none !important; } .hq3-card { right: 12px; width: auto; } }
			</style>
			<div class="hq3">
				<div class="hq3-stage">
					<div class="hq3-canvas" tabindex="0"></div>
					<div class="hq3-labels"></div>
					<div class="hq3-top">
						<div class="hq3-title">
							<b><i class="hq3-dot live-dot"></i>${__("Savyant HQ · Ground floor")}</b>
							<span>${(PLAN.x2 - PLAN.x1).toFixed(1)} m × ${(PLAN.z2 - PLAN.z1).toFixed(1)} m · ${Math.round(area * SQFT).toLocaleString()} sq ft · <span class="banner"></span></span>
						</div>
						<div class="hq3-rooms">
							<button class="hq3-chip on" data-room="all">${__("Whole floor")}</button>
							${ROOMS.map((r) => `<button class="hq3-chip" data-room="${r.key}">${__(r.name)}</button>`).join("")}
						</div>
						<div class="hq3-right">
							<div class="hq3-kpi"><b class="k-q">-</b><span>${__("Qualified")}</span></div>
							<div class="hq3-kpi"><b class="k-a">-</b><span>${__("Approvals")}</span></div>
							<div class="hq3-kpi"><b class="k-s">-</b><span>${__("AI spend")}</span></div>
							<div class="hq3-seg">
								<button data-view="3d">3D</button><button data-view="top">${__("Plan")}</button><button data-view="visit">${__("Visit")}</button><button data-view="list">${__("List")}</button>
							</div>
							<button class="hq3-icon" data-act="team">${__("Team")}</button>
							<button class="hq3-icon" data-act="rooms">${__("Rooms")}</button>
							<button class="hq3-icon" data-act="names">${__("Names")}</button>
						</div>
					</div>
					<div class="hq3-panel hq3-team"></div>
					<div class="hq3-panel hq3-card"></div>
					<div class="hq3-panel hq3-visit"></div>
					<div class="hq3-pad">
						<span></span><button data-k="ArrowUp" title="${__("Forward")}">↑</button><span></span>
						<button data-k="ArrowLeft" title="${__("Turn left")}">↶</button><button data-k="ArrowDown" title="${__("Back")}">↓</button><button data-k="ArrowRight" title="${__("Turn right")}">↷</button>
					</div>
					<div class="hq3-pill hq3-legend">
						${["working", "needs", "failed", "idle"].map((s) => `<span class="hq3-state"><i class="hq3-dot" style="background:${hex(STATE_COLOR[s])}"></i>${this.state_label(s)}</span>`).join("")}
					</div>
					<div class="hq3-list"></div>
				</div>
			</div>
		`);
		const $b = $(this.page.body);
		this.$stage = $b.find(".hq3-stage");
		this.$canvas_host = $b.find(".hq3-canvas");
		this.$labels = $b.find(".hq3-labels");
		this.$banner = $b.find(".banner");
		this.$card = $b.find(".hq3-card");
		this.$team = $b.find(".hq3-team");
		this.$visit = $b.find(".hq3-visit");
		this.$pad = $b.find(".hq3-pad");
		this.$legend = $b.find(".hq3-legend");
		this.$list = $b.find(".hq3-list");
		$b.find("[data-room]").on("click", (e) => this.go_room(e.currentTarget.dataset.room));
		$b.find("[data-view]").on("click", (e) => this.set_mode(e.currentTarget.dataset.view));
		$b.find("[data-act]").on("click", (e) => this.on_tool(e.currentTarget.dataset.act));
		this.$card.on("click", ".x", () => this.$card.hide());
		this.$pad.on("pointerdown", "[data-k]", (e) => (this.keys[e.currentTarget.dataset.k] = true));
		this.$pad.on("pointerup pointerleave", "[data-k]", (e) => (this.keys[e.currentTarget.dataset.k] = false));
		this.$team.on("click", "[data-agent]", (e) => this.focus_agent(e.currentTarget.dataset.agent));
		this.$team.on("click", "[data-goroom]", (e) => this.go_room(e.currentTarget.dataset.goroom));
		this.render_tools();
	}

	state_label(s) {
		return { working: __("Working"), needs: __("Needs you"), failed: __("Failed"), idle: __("Idle") }[s];
	}

	render_tools() {
		const $b = $(this.page.body);
		$b.find('[data-act="names"]').toggleClass("on", this.names);
		$b.find('[data-act="rooms"]').toggleClass("on", this.room_labels);
		$b.find('[data-act="team"]').toggleClass("on", this.team_open);
		const side = this.team_open && this.mode !== "list" && window.innerWidth > 760;
		this.$team.toggle(side);
		if (this.$stage.hasClass("side") !== side) {
			this.$stage.toggleClass("side", side);
			this.resize();
		}
		$b.find("[data-view]").each((_, el) => $(el).toggleClass("on", el.dataset.view === this.mode));
	}

	on_tool(act) {
		if (act === "names") this.names = !this.names;
		if (act === "rooms") this.room_labels = !this.room_labels;
		if (act === "team") this.team_open = !this.team_open;
		store_set("names", this.names);
		store_set("rooms", this.room_labels);
		store_set("team", this.team_open);
		this.render_team();
		this.render_tools();
	}

	set_mode(mode) {
		if (this.mode === "visit" && mode !== "visit") this.end_visit();
		this.mode = mode;
		this.$list.toggle(mode === "list");
		if (mode === "list") this.render_list();
		else if (mode === "visit") this.start_visit(true);
		else this.fly_to(mode === "top" ? PLAN_CAM.pos : HOME_CAM.pos, mode === "top" ? PLAN_CAM.target : HOME_CAM.target, 1200);
		this.render_tools();
	}

	go_room(key) {
		$(this.page.body).find("[data-room]").each((_, el) => $(el).toggleClass("on", el.dataset.room === key));
		if (this.mode === "visit" || this.mode === "list") this.set_mode("3d");
		if (key === "all") return this.fly_to(this.mode === "top" ? PLAN_CAM.pos : HOME_CAM.pos, this.mode === "top" ? PLAN_CAM.target : HOME_CAM.target);
		const r = ROOMS.find((x) => x.key === key);
		const c = new THREE.Vector3((r.x1 + r.x2) / 2, 0.4, (r.z1 + r.z2) / 2);
		const span = Math.max(r.x2 - r.x1, r.z2 - r.z1);
		const dist = 2.5 + span * 1.15;
		const pos = this.mode === "top" ? c.clone().add(new THREE.Vector3(0, dist * 1.6, 0.2)) : c.clone().add(new THREE.Vector3(dist * 0.4, dist * 0.95, dist * 0.85));
		this.fly_to(pos, c);
	}

	// ------------------------------------------------------------------ scene

	current_theme() {
		return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
	}

	make_scene() {
		this.theme = this.current_theme();
		const T = THEMES[this.theme];
		this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
		this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
		this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
		this.renderer.shadowMap.enabled = true;
		this.renderer.shadowMap.type = THREE.PCFShadowMap;
		this.$canvas_host.append(this.renderer.domElement);

		this.scene = new THREE.Scene();
		this.scene.background = new THREE.Color(T.bg);
		const pmrem = new THREE.PMREMGenerator(this.renderer);
		this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
		this.scene.environmentIntensity = T.env;

		this.camera = new THREE.PerspectiveCamera(34, 1, 0.1, 200);
		this.camera.position.copy(HOME_CAM.pos);
		this.controls = new OrbitControls(this.camera, this.renderer.domElement);
		this.controls.target.copy(HOME_CAM.target);
		this.controls.enableDamping = true;
		this.controls.dampingFactor = 0.08;
		this.controls.maxPolarAngle = Math.PI / 2.25;
		this.controls.minDistance = 2.5;
		this.controls.maxDistance = 55;
		this.controls.addEventListener("start", () => (this.cam_tween = null));

		this.hemi = new THREE.HemisphereLight(0xffffff, 0x9a9a92, T.hemi);
		this.scene.add(this.hemi);
		this.sun = new THREE.DirectionalLight(0xfff4e6, T.sun);
		this.sun.position.set(6, 28, 10);
		this.sun.castShadow = true;
		this.sun.shadow.mapSize.set(4096, 4096);
		Object.assign(this.sun.shadow.camera, { left: -14, right: 14, top: 11, bottom: -11, near: 1, far: 60 });
		this.sun.shadow.bias = -0.0003;
		this.sun.shadow.normalBias = 0.02;
		this.scene.add(this.sun);

		this.make_materials(T);
		this.screen_textures = Object.fromEntries(["off", "working", "needs", "failed", "idle", "code"].map((s) => [s, screen_texture(s)]));
		this.build_floor();
		this.build_walls();
		this.build_rooms();

		this.ceo = this.make_person("ceo", { seed: 23, shirt: 0x2a2f38, jacket: true });
		this.place(this.ceo, CEO.x, CEO.z, CEO.rot, true);
		this.ceo.label = this.make_label();
		this.room_els = ROOMS.map((r) => ({
			el: this.make_label(),
			html: `<div class="hq3-room"><b>${esc(__(r.name))}</b><span>${Math.round((r.x2 - r.x1) * (r.z2 - r.z1) * SQFT)} sq ft</span></div>`,
			pos: new THREE.Vector3((r.x1 + r.x2) / 2, 0.05, r.key === "sales" || r.key === "dev" ? r.z1 + 0.32 : r.key === "entrance" ? 5.95 : (r.z1 + r.z2) / 2),
		}));

		this.resize_observer = new ResizeObserver(() => this.resize());
		this.resize_observer.observe(this.$stage[0]);
		this.resize();
		new MutationObserver(() => this.apply_theme()).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
	}

	floor_textures(T) {
		return {
			carpet: [tile_texture(T.carpet, T.carpetLine, 0.05), 0.6],
			wood: [wood_texture(T.wood, T.woodDark), 1.6],
			tile: [tile_texture(T.tile, T.tileLine, 0.02), 0.6],
			stone: [tile_texture(T.stone, T.tileLine, 0.025), 0.9],
		};
	}

	make_materials(T) {
		const std = (color, rough = 0.7, metal = 0, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, ...extra });
		this.ftex = this.floor_textures(T);
		this.mats = {
			wall: std(T.wall, 0.9),
			cap: std(T.wallCap, 0.8),
			desk: std(0xffffff, 0.45, 0, { map: wood_texture(T.desk, "#cbbfa9") }),
			metal: std(T.metal, 0.45, 0.6),
			chrome: std(T.chrome, 0.25, 0.9),
			fabric: std(T.fabric, 0.95),
			chair: std(T.chair, 0.6, 0.1),
			mesh: std(T.chair, 0.85, 0, { transparent: true, opacity: 0.9 }),
			sofa: std(T.sofa, 0.95),
			glass: new THREE.MeshPhysicalMaterial({ color: T.glass, roughness: 0.05, transparent: true, opacity: 0.2, depthWrite: false }),
			frost: std(0xffffff, 0.9, 0, { transparent: true, opacity: 0.55 }),
			window: std(0xcfe3f5, 0.1, 0, { emissive: 0xbfd8ef, emissiveIntensity: this.theme === "dark" ? 0.12 : 0.55 }),
			white: std(0xf4f4f2, 0.5),
			stone_top: std(0xd9d6cf, 0.3),
			porcelain: std(0xfbfbfa, 0.15),
			plant: std(0x3f7d4a, 0.8),
			plant2: std(0x55925a, 0.8),
			pot: std(0xe8e4dc, 0.6),
			ceramic: std(0xf6f6f4, 0.35),
			accent: std(0x1f3a5f, 0.6),
			mat: std(0x2b2e33, 1),
			book: [0x6d4c41, 0x37474f, 0x8d6e63, 0x546e7a, 0x9e9d24, 0x455a64].map((c) => std(c, 0.8)),
		};
	}

	apply_theme() {
		const theme = this.current_theme();
		if (theme === this.theme || !this.scene) return;
		this.theme = theme;
		const T = THEMES[theme];
		this.scene.background.setHex(T.bg);
		this.scene.environmentIntensity = T.env;
		this.sun.intensity = T.sun;
		this.hemi.intensity = T.hemi;
		this.ftex = this.floor_textures(T);
		for (const f of this.floors) this.set_floor_map(f.mesh, f.kind, f.w, f.d);
		this.mats.desk.map = wood_texture(T.desk, "#cbbfa9");
		this.mats.desk.needsUpdate = true;
		for (const [k, c] of [["wall", T.wall], ["cap", T.wallCap], ["metal", T.metal], ["chrome", T.chrome], ["fabric", T.fabric], ["chair", T.chair], ["mesh", T.chair], ["sofa", T.sofa], ["glass", T.glass]]) this.mats[k].color.setHex(c);
		this.mats.window.emissiveIntensity = theme === "dark" ? 0.12 : 0.55;
	}

	// ------------------------------------------------------------------ helpers

	add(mesh, cast = true, parent = null) {
		mesh.castShadow = cast;
		mesh.receiveShadow = true;
		(parent || this.scene).add(mesh);
		return mesh;
	}
	box(w, h, d, mat, x, y, z, cast = true, parent = null) {
		const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
		m.position.set(x, y, z);
		return this.add(m, cast, parent);
	}
	rbox(w, h, d, mat, x, y, z, r = 0.03, cast = true, parent = null) {
		const m = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2, h / 2, d / 2)), mat);
		m.position.set(x, y, z);
		return this.add(m, cast, parent);
	}
	cyl(r1, r2, h, mat, x, y, z, seg = 16, parent = null) {
		const m = new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, h, seg), mat);
		m.position.set(x, y, z);
		return this.add(m, true, parent);
	}
	/** an obstacle for the walking visitor: an axis-aligned footprint */
	block(x1, x2, z1, z2) {
		this.colliders.push({ x1: Math.min(x1, x2), x2: Math.max(x1, x2), z1: Math.min(z1, z2), z2: Math.max(z1, z2) });
	}
	set_floor_map(mesh, kind, w, d) {
		const [tex, size] = this.ftex[kind];
		const t = tex.clone();
		t.needsUpdate = true;
		t.repeat.set(w / size, d / size);
		mesh.material.map = t;
		mesh.material.needsUpdate = true;
	}
	floor(kind, x1, x2, z1, z2, y = 0.006) {
		const w = x2 - x1, d = z2 - z1;
		const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: kind === "tile" ? 0.35 : kind === "wood" ? 0.5 : 0.95 }));
		m.rotation.x = -Math.PI / 2;
		m.position.set((x1 + x2) / 2, y, (z1 + z2) / 2);
		m.receiveShadow = true;
		this.scene.add(m);
		this.set_floor_map(m, kind, w, d);
		this.floors.push({ mesh: m, kind, w, d });
		return m;
	}
	wall(dir, a, b, c, h = 2.7, t = 0.12) {
		const len = Math.abs(b - a), mid = (a + b) / 2;
		const [w, d, x, z] = dir === "x" ? [len, t, mid, c] : [t, len, c, mid];
		this.box(w, h, d, this.mats.wall, x, h / 2, z, true);
		this.box(w + 0.002, 0.012, d + 0.002, this.mats.cap, x, h + 0.006, z, false);
		this.block(x - w / 2, x + w / 2, z - d / 2, z + d / 2);
	}
	glass(dir, a, b, c, h = 2.5, frosted = true) {
		const len = Math.abs(b - a), mid = (a + b) / 2;
		const along = (v, o) => (dir === "x" ? v : o);
		this.box(along(len, 0.02), h, along(0.02, len), this.mats.glass, along(mid, c), h / 2, along(c, mid), false);
		if (frosted) this.box(along(len, 0.022), 0.35, along(0.022, len), this.mats.frost, along(mid, c), 1.25, along(c, mid), false);
		for (const y of [0.03, h]) this.box(along(len, 0.05), 0.05, along(0.05, len), this.mats.chrome, along(mid, c), y, along(c, mid), false);
		for (const p of [a, b]) this.box(0.05, h, 0.05, this.mats.chrome, along(p, c), h / 2, along(c, p), false);
		this.block(along(a, c - 0.05), along(b, c + 0.05), along(c - 0.05, a), along(c + 0.05, b));
	}
	door(x, z, rotY, w = 0.85, glazed = false) {
		const g = new THREE.Group();
		g.position.set(x, 0, z);
		g.rotation.y = rotY;
		this.scene.add(g);
		this.box(w, 2.1, glazed ? 0.02 : 0.04, glazed ? this.mats.glass : this.mats.desk, w / 2, 1.05, 0, !glazed, g);
		if (glazed) for (const y of [0.03, 2.1]) this.box(w, 0.05, 0.05, this.mats.chrome, w / 2, y, 0, false, g);
		else this.box(0.02, 0.02, 0.12, this.mats.chrome, w - 0.08, 1.0, 0, false, g);
	}
	window_strip(dir, a, b, c) {
		const len = Math.abs(b - a), mid = (a + b) / 2;
		const along = (v, o) => (dir === "x" ? v : o);
		this.box(along(len, 0.04), 1.6, along(0.04, len), this.mats.window, along(mid, c), 1.6, along(c, mid), false);
		const n = Math.max(1, Math.round(len / 1.2));
		for (let i = 0; i <= n; i++) {
			const p = a + ((b - a) * i) / n;
			this.box(along(0.05, 0.08), 1.66, along(0.08, 0.05), this.mats.metal, along(p, c), 1.6, along(c, p), false);
		}
	}
	plant(x, z, s = 1) {
		this.cyl(0.2 * s, 0.15 * s, 0.4 * s, this.mats.pot, x, 0.2 * s, z, 20);
		for (let i = 0; i < 7; i++) {
			const leaf = new THREE.Mesh(new THREE.SphereGeometry(0.19 * s, 12, 10), i % 2 ? this.mats.plant : this.mats.plant2);
			const a = (i / 7) * Math.PI * 2;
			leaf.scale.set(1, 1.5, 0.6);
			leaf.position.set(x + Math.cos(a) * 0.11 * s, (0.55 + (i % 3) * 0.14) * s, z + Math.sin(a) * 0.11 * s);
			leaf.rotation.set(Math.cos(a) * 0.4, a, Math.sin(a) * 0.4);
			this.add(leaf);
		}
		this.block(x - 0.22 * s, x + 0.22 * s, z - 0.22 * s, z + 0.22 * s);
	}
	sign(text, x, y, z, rotY, w, opts) {
		const tex = text_texture(text, opts);
		const m = new THREE.Mesh(new THREE.PlaneGeometry(w, (w * 128) / 1024), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }));
		m.position.set(x, y, z);
		m.rotation.y = rotY;
		this.scene.add(m);
		return m;
	}

	// ------------------------------------------------------------------ building

	build_floor() {
		this.floor("carpet", PLAN.x1, PLAN.x2, PLAN.z1, PLAN.z2, 0.003);
		this.floor("wood", ROOMS[3].x1, ROOMS[3].x2, BACK.z1, BACK.z2);
		this.floor("wood", ROOMS[4].x1, ROOMS[4].x2, BACK.z1, BACK.z2);
		this.floor("tile", 4.2, 9.0, BACK.z1, BACK.z2);
		this.floor("tile", 6.6, 9.0, 1.65, PLAN.z2);
		this.floor("stone", PLAN.x1, 6.6, BAY.z2, PLAN.z2);
		this.floor("stone", SPINE_X - 0.6, SPINE_X + 0.6, BAY.z1, BAY.z2, 0.007); // walkway
		const mat = new THREE.Mesh(new THREE.PlaneGeometry(1.8, 0.8), this.mats.mat);
		mat.rotation.x = -Math.PI / 2;
		mat.position.set(SPINE_X, 0.01, PLAN.z2 - 0.5);
		this.scene.add(mat);
		this.box(PLAN.x2 - PLAN.x1 + 0.3, 0.2, PLAN.z2 - PLAN.z1 + 0.3, this.mats.cap, 0, -0.101, 0, false); // slab
	}

	build_walls() {
		const H = 2.9, LOW = 1.0;
		// exterior: back and left full height with windows; front and right cut away so the plan stays readable
		this.wall("x", PLAN.x1 - 0.1, PLAN.x2 + 0.1, PLAN.z1, H, 0.2);
		this.wall("z", PLAN.z1, PLAN.z2, PLAN.x1, H, 0.2);
		for (const r of ROOMS.filter((r) => r.z1 === BACK.z1)) this.window_strip("x", r.x1 + 0.5, r.x2 - 0.5, PLAN.z1 + 0.11);
		this.window_strip("z", BAY.z2 + 0.4, PLAN.z2 - 0.5, PLAN.x1 + 0.11);
		this.wall("x", PLAN.x1 - 0.1, SPINE_X - 0.9, PLAN.z2, LOW, 0.2);
		this.wall("x", SPINE_X + 0.9, PLAN.x2 + 0.1, PLAN.z2, LOW, 0.2);
		this.wall("z", PLAN.z1, PLAN.z2, PLAN.x2, LOW, 0.2);
		this.door(SPINE_X - 0.9, PLAN.z2, Math.PI / 3, 0.88, true);
		this.door(SPINE_X + 0.9, PLAN.z2, Math.PI - Math.PI / 3, 0.88, true);

		// office row: party walls, glass fronts, doors on the same side of every room
		for (const x of [-4.2, 0.0, 4.2]) this.wall("z", BACK.z1, BACK.z2, x);
		for (const key of ["ceo", "cto", "hr"]) {
			const r = ROOMS.find((x) => x.key === key);
			const [d1, d2] = DOORS[key];
			this.glass("x", r.x1, d1, BACK.z2);
			this.glass("x", d2, r.x2, BACK.z2);
			this.door(d1, BACK.z2, -Math.PI / 2.4, d2 - d1);
			this.sign(__(r.name).toUpperCase(), (r.x1 + d1) / 2, 2.15, BACK.z2 + 0.03, 0, 1.8, { color: "#3b3f45", font: "600 52px Inter, system-ui, sans-serif" });
		}
		this.wall("x", 4.2, DOORS.pantry[0], BACK.z2);
		this.wall("x", DOORS.pantry[1], 9.0, BACK.z2);
		this.sign(__("PANTRY"), (DOORS.pantry[1] + 9) / 2, 2.15, BACK.z2 + 0.07, 0, 1.4, { color: "#3b3f45", font: "600 52px Inter, system-ui, sans-serif" });

		// toilet block (doors on the walkway side)
		const T = ROOMS.find((r) => r.key === "toilet");
		this.wall("z", T.z1, 2.1, T.x1, 2.5);
		this.wall("z", 2.9, 4.5, T.x1, 2.5);
		this.wall("z", 5.3, T.z2, T.x1, 2.5);
		this.wall("x", T.x1, T.x2, T.z1, 2.5);
		this.wall("x", T.x1, T.x2, 4.05, 2.5);
		this.door(T.x1, 2.1, -Math.PI / 2 - 0.6, 0.78);
		this.door(T.x1, 4.5, -Math.PI / 2 - 0.6, 0.78);
		this.sign(__("TOILETS"), T.x1 - 0.07, 2.2, 3.3, -Math.PI / 2, 1.2, { color: "#3b3f45", font: "600 52px Inter, system-ui, sans-serif" });

		// low dividers between the team bays and reception, open on the walkway
		const LOWDIV = 1.05;
		for (const [a, b] of [[PLAN.x1, SPINE_X - 0.6], [SPINE_X + 0.6, 6.6]]) {
			this.rbox(b - a, LOWDIV, 0.12, this.mats.fabric, (a + b) / 2, LOWDIV / 2, BAY.z2, 0.02);
			this.block(a, b, BAY.z2 - 0.06, BAY.z2 + 0.06);
		}
	}

	build_rooms() {
		const M = this.mats;
		// CEO office
		this.exec_desk(CEO.x, -4.9, 2.0);
		this.chair(CEO.x, CEO.z, CEO.rot, true);
		for (const x of [CEO.x - 0.55, CEO.x + 0.55]) this.chair(x, -4.0, 0);
		this.sofa(-8.55, -4.35, Math.PI / 2, 2.0);
		this.bookshelf(-4.43, -4.35, -Math.PI / 2, 2.0);
		this.plant(-8.6, -2.75, 1.0);
		this.plant(-4.65, -6.0, 0.9);
		// CTO office
		this.exec_desk(-2.1, -4.9, 1.8);
		this.chair(-2.1, -5.75, Math.PI, true);
		this.chair(-2.1, -4.0, 0);
		this.round_table(-3.45, -3.05, 0.35, 2);
		this.rbox(0.04, 0.9, 1.6, M.white, -4.13, 1.45, -4.35, 0.01); // whiteboard
		this.plant(-0.35, -6.0, 0.9);
		// HR team
		for (const x of [1.1, 3.1]) this.workstation({ x, z: -5.7, face: 0, seat: new THREE.Vector3(x, 0, -4.8) }, "off");
		this.rbox(0.5, 1.3, 0.6, M.metal, 0.4, 0.65, -2.8, 0.01);
		this.block(0.15, 0.65, -3.1, -2.5);
		this.round_table(2.1, -3.2, 0.35, 2);
		// pantry
		this.rbox(3.6, 0.9, 0.6, M.white, 6.6, 0.45, -6.05, 0.01);
		this.rbox(3.65, 0.04, 0.64, M.stone_top, 6.6, 0.92, -6.05, 0.01);
		this.rbox(3.6, 0.7, 0.35, M.white, 6.6, 1.85, -6.18, 0.01);
		this.rbox(0.3, 0.38, 0.3, M.metal, 5.2, 1.13, -6.1, 0.03); // coffee machine
		this.cyl(0.18, 0.18, 0.02, M.chrome, 7.4, 0.95, -6.05, 20); // sink
		this.block(4.8, 8.4, -6.35, -5.75);
		this.rbox(0.7, 1.9, 0.65, M.chrome, 8.6, 0.95, -5.0, 0.02); // fridge
		this.block(8.25, 8.95, -5.35, -4.65);
		this.round_table(PANTRY.x, PANTRY.z, 0.55, 0, 0.74);
		for (const s of PANTRY_SPOTS.filter((s) => s.seated)) this.stool(s.x, s.z);
		// team bays: dividers, desks and the sales wall display
		for (const cx of [-7.2, -3.6, 1.2, 4.8]) {
			this.rbox(2.76, 0.42, 0.03, M.fabric, cx, 0.97, BAY_Z, 0.012);
			this.block(cx - 1.42, cx + 1.42, BAY_Z - 0.78, BAY_Z + 0.78);
		}
		this.desk_meshes = new Map();
		for (const d of DESKS) this.desk_meshes.set(d, this.workstation(d, d.team === "dev" ? "code" : "off", true));
		this.screen_canvas = document.createElement("canvas");
		this.screen_canvas.width = 1280;
		this.screen_canvas.height = 720;
		this.screen_tex = new THREE.CanvasTexture(this.screen_canvas);
		this.screen_tex.colorSpace = THREE.SRGBColorSpace;
		const screen = new THREE.Mesh(new THREE.PlaneGeometry(2.2, 1.24), new THREE.MeshBasicMaterial({ map: this.screen_tex, toneMapped: false }));
		screen.rotation.y = Math.PI / 2;
		screen.position.set(PLAN.x1 + 0.14, 1.6, BAY_Z);
		screen.userData.kind = "screen";
		this.scene.add(screen);
		const bezel = this.rbox(0.04, 1.32, 2.28, M.metal, PLAN.x1 + 0.11, 1.6, BAY_Z, 0.015);
		bezel.userData.kind = "screen";
		this.clickables = [screen, bezel];
		this.sign(__("SALES TEAM"), -5.4, 1.42, BAY.z2 + 0.07, 0, 2.0, { color: "#3b3f45", font: "600 52px Inter, system-ui, sans-serif" });
		this.sign(__("DEVELOPMENT TEAM"), 3.0, 1.42, BAY.z2 + 0.07, 0, 2.6, { color: "#3b3f45", font: "600 52px Inter, system-ui, sans-serif" });
		// utility nook between the corridor and the toilets
		this.rbox(0.35, 1.1, 0.35, M.white, 7.2, 0.55, 1.25, 0.03); // water cooler
		this.cyl(0.12, 0.12, 0.35, new THREE.MeshStandardMaterial({ color: 0x9ccbe8, transparent: true, opacity: 0.7 }), 7.2, 1.27, 1.25, 16);
		this.rbox(0.6, 0.45, 0.5, M.white, 8.4, 0.75, 1.3, 0.03); // printer
		this.rbox(0.6, 0.5, 0.5, M.metal, 8.4, 0.25, 1.3, 0.01);
		this.block(6.95, 8.75, 1.0, 1.6);
		this.plant(8.6, -0.35, 0.9);
		// reception and waiting area
		const rx = -5.4, rz = 5.2;
		this.rbox(2.6, 1.08, 0.55, M.white, rx, 0.54, rz, 0.04);
		this.rbox(2.7, 0.05, 0.65, M.desk, rx, 1.1, rz, 0.02);
		this.rbox(2.4, 0.03, 0.02, M.accent, rx, 0.48, rz + 0.29, 0.005);
		this.sign("SAVYANT SYSTEMS", rx, 0.78, rz + 0.285, 0, 2.2, { color: "#1f3a5f", font: "700 74px Inter, system-ui, sans-serif" });
		this.chair(rx, rz - 0.75, Math.PI);
		this.block(rx - 1.35, rx + 1.35, rz - 0.33, rz + 0.33);
		this.sofa(3.0, 5.95, Math.PI, 2.4);
		this.block(1.8, 4.2, 5.55, 6.4);
		this.round_table(3.0, 5.1, 0.35, 0, 0.42);
		this.block(2.65, 3.35, 4.75, 5.45);
		this.plant(-8.6, 6.0, 1.1);
		this.plant(6.15, 6.0, 1.1);
		this.plant(SPINE_X - 0.95, BAY.z2 + 0.3, 0.7);
		this.plant(SPINE_X + 0.95, BAY.z2 + 0.3, 0.7);
		// toilets: WC, basin and mirror in each cubicle
		for (const [z1, z2] of [[1.65, 4.05], [4.05, 6.45]]) {
			const zc = (z1 + z2) / 2;
			this.rbox(0.6, 0.4, 0.38, M.porcelain, 8.55, 0.2, zc - 0.45, 0.12);
			this.rbox(0.16, 0.35, 0.4, M.porcelain, 8.85, 0.55, zc - 0.45, 0.04);
			this.rbox(0.38, 0.1, 0.5, M.porcelain, 8.75, 0.85, zc + 0.6, 0.04);
			this.box(0.02, 0.7, 0.5, M.chrome, 8.93, 1.5, zc + 0.6, false);
		}
	}

	workstation(d, screen_state, nameplate = false) {
		const M = this.mats;
		const g = new THREE.Group();
		g.position.set(d.x, 0, d.z);
		g.rotation.y = d.face;
		this.scene.add(g);
		this.rbox(1.36, 0.035, 0.7, M.desk, 0, 0.74, 0, 0.012, true, g);
		for (const sx of [-0.64, 0.64]) this.rbox(0.04, 0.72, 0.62, M.metal, sx, 0.36, 0, 0.008, true, g);
		this.cyl(0.018, 0.018, 0.3, M.metal, 0, 0.9, -0.24, 8, g);
		this.rbox(0.56, 0.34, 0.022, M.metal, 0, 1.08, -0.22, 0.008, true, g);
		const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.53, 0.31), new THREE.MeshBasicMaterial({ map: this.screen_textures[screen_state] }));
		screen.position.set(0, 1.08, -0.208);
		g.add(screen);
		this.rbox(0.4, 0.014, 0.13, M.white, -0.05, 0.763, 0.06, 0.004, false, g);
		this.rbox(0.06, 0.02, 0.09, M.white, 0.28, 0.765, 0.08, 0.009, false, g);
		this.cyl(0.035, 0.03, 0.09, M.ceramic, 0.52, 0.8, -0.12, 12, g);
		let plate = null;
		if (nameplate) {
			plate = new THREE.Mesh(new THREE.PlaneGeometry(0.6, 0.075), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0 }));
			plate.position.set(0, 1.205, -0.34);
			plate.rotation.y = 0;
			g.add(plate);
		}
		this.chair(d.seat.x, d.seat.z, d.face);
		return { group: g, screen, plate };
	}

	chair(x, z, rot, exec = false) {
		const M = this.mats;
		const g = new THREE.Group();
		g.position.set(x, 0, z);
		g.rotation.y = rot;
		this.scene.add(g);
		this.rbox(0.48, 0.07, 0.46, M.chair, 0, 0.48, 0.02, 0.03, true, g);
		const back = this.rbox(0.44, exec ? 0.75 : 0.52, 0.05, exec ? M.chair : M.mesh, 0, exec ? 0.92 : 0.82, 0.25, 0.04, true, g);
		back.rotation.x = -0.1;
		this.cyl(0.022, 0.022, 0.34, M.chrome, 0, 0.27, 0.02, 10, g);
		for (let i = 0; i < 5; i++) {
			const a = (i / 5) * Math.PI * 2;
			const leg = this.rbox(0.28, 0.025, 0.035, M.metal, Math.cos(a) * 0.14, 0.05, Math.sin(a) * 0.14 + 0.02, 0.008, true, g);
			leg.rotation.y = -a;
			this.cyl(0.022, 0.022, 0.03, M.metal, Math.cos(a) * 0.27, 0.02, Math.sin(a) * 0.27 + 0.02, 8, g);
		}
	}

	stool(x, z) {
		this.cyl(0.18, 0.18, 0.05, this.mats.fabric, x, 0.47, z, 20);
		this.cyl(0.02, 0.02, 0.45, this.mats.chrome, x, 0.23, z, 8);
		this.cyl(0.16, 0.16, 0.015, this.mats.chrome, x, 0.01, z, 20);
	}

	round_table(x, z, r, chairs = 0, h = 0.74) {
		this.cyl(r, r, 0.035, this.mats.desk, x, h, z, 32);
		this.cyl(0.03, 0.03, h, this.mats.metal, x, h / 2, z, 10);
		this.cyl(r * 0.5, r * 0.5, 0.02, this.mats.metal, x, 0.01, z, 24);
		this.block(x - r, x + r, z - r, z + r);
		for (let i = 0; i < chairs; i++) {
			const a = (i / chairs) * Math.PI * 2;
			this.stool(x + Math.cos(a) * (r + 0.32), z + Math.sin(a) * (r + 0.32));
		}
	}

	exec_desk(x, z, w) {
		const M = this.mats;
		this.rbox(w, 0.045, 0.85, M.desk, x, 0.75, z, 0.015);
		this.rbox(w, 0.68, 0.04, M.desk, x, 0.38, z + 0.4, 0.008);
		for (const sx of [-w / 2 + 0.03, w / 2 - 0.03]) this.rbox(0.04, 0.72, 0.8, M.metal, x + sx, 0.36, z, 0.008);
		this.rbox(0.56, 0.34, 0.022, M.metal, x, 1.08, z - 0.22, 0.008);
		this.cyl(0.018, 0.018, 0.3, M.metal, x, 0.9, z - 0.25, 8);
		this.rbox(0.32, 0.02, 0.22, M.metal, x + 0.55, 0.78, z + 0.05, 0.008);
		this.block(x - w / 2, x + w / 2, z - 0.43, z + 0.43);
	}

	bookshelf(x, z, rot, w) {
		const M = this.mats;
		const g = new THREE.Group();
		g.position.set(x, 0, z);
		g.rotation.y = rot;
		this.scene.add(g);
		this.rbox(w, 1.9, 0.34, M.desk, 0, 0.95, 0, 0.01, true, g);
		for (let s = 0; s < 4; s++) {
			const y = 0.3 + s * 0.44;
			let bx = -w / 2 + 0.08;
			while (bx < w / 2 - 0.12) {
				const bw = 0.035 + Math.random() * 0.045, h = 0.24 + Math.random() * 0.12;
				this.box(bw, h, 0.22, M.book[Math.floor(Math.random() * M.book.length)], bx + bw / 2, y + h / 2, 0.06, false, g);
				bx += bw + 0.004 + (Math.random() < 0.1 ? 0.14 : 0);
			}
		}
		const horiz = Math.abs(Math.sin(rot)) > 0.5;
		this.block(x - (horiz ? 0.17 : w / 2), x + (horiz ? 0.17 : w / 2), z - (horiz ? w / 2 : 0.17), z + (horiz ? w / 2 : 0.17));
	}

	sofa(x, z, rot, len) {
		const M = this.mats;
		const g = new THREE.Group();
		g.position.set(x, 0, z);
		g.rotation.y = rot;
		this.scene.add(g);
		this.rbox(len, 0.2, 0.82, M.sofa, 0, 0.19, 0, 0.05, true, g);
		const seats = Math.max(2, Math.round(len / 1.0));
		const w = (len - 0.3) / seats;
		for (let i = 0; i < seats; i++) this.rbox(w - 0.03, 0.13, 0.66, M.sofa, -len / 2 + 0.15 + w / 2 + i * w, 0.35, 0.05, 0.05, true, g);
		this.rbox(len, 0.45, 0.18, M.sofa, 0, 0.52, -0.32, 0.07, true, g);
		for (const s of [-1, 1]) this.rbox(0.15, 0.38, 0.82, M.sofa, s * (len / 2 - 0.075), 0.38, 0, 0.05, true, g);
		const horiz = Math.abs(Math.sin(rot)) > 0.5;
		this.block(x - (horiz ? 0.42 : len / 2), x + (horiz ? 0.42 : len / 2), z - (horiz ? len / 2 : 0.42), z + (horiz ? len / 2 : 0.42));
	}

	// ------------------------------------------------------------------ people (jointed personas)

	make_person(key, { seed, shirt, jacket }) {
		const std = (c, r = 0.8) => new THREE.MeshStandardMaterial({ color: c, roughness: r });
		const top = std(shirt ?? SHIRTS[seed % SHIRTS.length], 0.85);
		const bottom = std(TROUSERS[(seed >> 2) % TROUSERS.length], 0.8);
		const skin = std(SKIN[(seed >> 1) % SKIN.length], 0.55);
		const hair = std(HAIR[(seed >> 3) % HAIR.length], 0.9);
		const shoe = std(0x1b1b1b, 0.45);
		const style = (seed >> 5) % 3;
		const root = new THREE.Group();
		const body = new THREE.Group();
		root.add(body);
		const mesh = (geo, mat, x, y, z, parent = body) => {
			const m = new THREE.Mesh(geo, mat);
			m.position.set(x, y, z);
			m.castShadow = true;
			m.userData.agent = key;
			parent.add(m);
			return m;
		};
		const joint = (parent, x, y, z) => {
			const j = new THREE.Group();
			j.position.set(x, y, z);
			parent.add(j);
			return j;
		};
		const legs = [-0.095, 0.095].map((sx) => {
			const hip = joint(body, sx, 0.93, 0);
			mesh(new THREE.CapsuleGeometry(0.068, 0.32, 4, 12), bottom, 0, -0.22, 0, hip);
			const knee = joint(hip, 0, -0.45, 0);
			mesh(new THREE.CapsuleGeometry(0.052, 0.34, 4, 12), bottom, 0, -0.21, 0, knee);
			mesh(new THREE.BoxGeometry(0.09, 0.06, 0.23), shoe, 0, -0.45, -0.045, knee);
			return { hip, knee };
		});
		const pelvis = mesh(new THREE.CapsuleGeometry(0.115, 0.14, 4, 14), bottom, 0, 0.96, 0);
		pelvis.rotation.z = Math.PI / 2;
		pelvis.scale.set(1, 1, 0.78);
		const profile = [[0.135, 0], [0.145, 0.1], [0.16, 0.26], [0.18, 0.4], [0.175, 0.47], [0.12, 0.53], [0.05, 0.56]].map(([r, y]) => new THREE.Vector2(r, y));
		const torso = mesh(new THREE.LatheGeometry(profile, 24), top, 0, 0.99, 0);
		torso.scale.set(1.12, 1, 0.74);
		if (jacket) {
			mesh(new THREE.BoxGeometry(0.07, 0.3, 0.01), std(0xf2f2f2, 0.6), 0, 1.37, -0.125);
			mesh(new THREE.BoxGeometry(0.025, 0.22, 0.012), std(0x7a1f2b, 0.6), 0, 1.35, -0.132);
		}
		const arms = [-0.215, 0.215].map((sx) => {
			const shoulder = joint(body, sx, 1.46, 0);
			shoulder.rotation.z = sx < 0 ? 0.05 : -0.05;
			mesh(new THREE.CapsuleGeometry(0.048, 0.22, 4, 10), top, 0, -0.15, 0, shoulder);
			const elbow = joint(shoulder, 0, -0.3, 0);
			mesh(new THREE.CapsuleGeometry(0.04, 0.2, 4, 10), top, 0, -0.13, 0, elbow);
			const hand = mesh(new THREE.SphereGeometry(0.042, 12, 10), skin, 0, -0.29, -0.005, elbow);
			hand.scale.set(0.8, 1.15, 0.6);
			return { shoulder, elbow };
		});
		mesh(new THREE.CylinderGeometry(0.045, 0.05, 0.08, 12), skin, 0, 1.57, 0);
		const head = mesh(new THREE.SphereGeometry(0.105, 24, 18), skin, 0, 1.7, 0);
		head.scale.set(0.88, 1.08, 0.96);
		for (const ex of [-0.034, 0.034]) mesh(new THREE.SphereGeometry(0.011, 8, 6), std(0x1a1a1a, 0.3), ex, 0.012, -0.094, head);
		mesh(new THREE.SphereGeometry(0.02, 8, 6), skin, 0, -0.012, -0.102, head);
		const cap = mesh(new THREE.SphereGeometry(0.112, 24, 14, 0, Math.PI * 2, 0, Math.PI * 0.55), hair, 0, 0.012, 0.01, head);
		cap.rotation.x = 0.3;
		if (style === 1) mesh(new RoundedBoxGeometry(0.2, 0.24, 0.07, 3, 0.03), hair, 0, -0.07, 0.07, head);
		if (style === 2) mesh(new THREE.SphereGeometry(0.045, 12, 10), hair, 0, 0.07, 0.095, head);
		this.scene.add(root);
		return { key, root, body, legs, arms, head, seated: false, path: [], phase: (seed % 100) / 15 };
	}

	place(p, x, z, rot, seated) {
		p.root.position.set(x, 0, z);
		p.root.rotation.y = rot;
		p.rot = rot;
		p.seated = seated;
		p.path = [];
	}

	make_label() {
		const el = document.createElement("div");
		el.className = "hq3-l";
		this.$labels[0].appendChild(el);
		return el;
	}

	// ------------------------------------------------------------------ data

	refresh() {
		this.last_refresh = Date.now();
		return frappe.call("savyant_hq.api.get_office_data").then((r) => {
			this.data = r.message;
			this.render_kpis();
			if (this.no_3d) return this.data_only();
			this.sync_people();
			if (!this.replaying) this.apply_live_states();
			this.draw_screen();
			this.render_banner();
			this.render_team();
			if (this.mode === "list") this.render_list();
		});
	}

	render_kpis() {
		const s = this.data.stats || {};
		const $b = $(this.page.body);
		$b.find(".k-q").text(`${s.qualified_today ?? 0} / ${s.daily_target ?? 10}`);
		$b.find(".k-a").text(s.drafts_pending_approval || 0);
		$b.find(".k-s").text("$" + Number(s.spent_today_usd || 0).toFixed(2));
	}

	data_only() {
		this.mode = "list";
		this.people = {};
		(this.data.agents || []).forEach((a) => {
			const s = this.live_state(a);
			this.people[a.name] = { agent: a, state: s.state, activity: s.activity, where: "desk" };
		});
		this.$list.show();
		this.render_list();
	}

	sync_people() {
		const agents = (this.data.agents || []).slice().sort((a, b) => (a.agent_class === b.agent_class ? (a.sequence || 0) - (b.sequence || 0) : a.agent_class === "Primary" ? -1 : 1));
		agents.forEach((a, i) => {
			let p = this.people[a.name];
			if (!p) {
				const desk = SALES_DESKS[i % SALES_DESKS.length];
				p = this.make_person(a.name, { seed: hash(a.name) });
				p.desk = desk;
				p.spot = PANTRY_SPOTS[i % PANTRY_SPOTS.length];
				const dm = this.desk_meshes.get(desk);
				p.screen = dm.screen;
				if (dm.plate) {
					dm.plate.material = new THREE.MeshBasicMaterial({ map: text_texture(a.agent_name, { w: 1024, h: 128, color: "#2b2f36", font: "600 66px Inter, system-ui, sans-serif", spacing: "2px" }), transparent: true });
					dm.plate.rotation.y = Math.PI; // readable from the person's side of the divider
				}
				p.label = this.make_label();
				p.state = "idle";
				p.activity = "";
				this.place(p, desk.seat.x, desk.seat.z, desk.face, true);
				p.where = "desk";
				p.fresh = true;
				this.people[a.name] = p;
			}
			p.agent = a;
		});
		this.ceo.name = this.data.user_name || __("CEO");
	}

	live_state(a) {
		const d = this.data;
		const t = (d.last_task || {})[a.name];
		const log = (d.last_log || {})[a.name];
		const pending = (d.pending_by_agent || {})[a.name] || 0;
		if (t && (t.status === "Running" || (t.status === "Queued" && d.active_run))) {
			const act = log ? activity_from_log(log) : __("Working");
			return { state: "working", activity: t.company && !/·/.test(act) ? `${act} · ${t.company}` : act };
		}
		if (pending) return { state: "needs", activity: __("{0} draft(s) awaiting your approval", [pending]) };
		if (t && t.status === "Failed") return { state: "failed", activity: __("Last task failed") };
		return { state: "idle", activity: a.enabled ? __("Available") : __("Disabled") };
	}

	apply_live_states() {
		for (const p of Object.values(this.people)) {
			const s = this.live_state(p.agent);
			this.set_state(p, s.state, s.activity);
		}
	}

	set_state(p, state, activity) {
		p.state = state;
		p.activity = activity || "";
		if (p.screen) {
			p.screen.material.map = this.screen_textures[p.agent.enabled ? state : "off"];
			p.screen.material.needsUpdate = true;
		}
		this.update_position(p);
		this.render_team_soon();
	}

	update_position(p) {
		const at_desk = this.replaying || p.state !== "idle" || (this.data && this.data.office_hours);
		const want = at_desk ? "desk" : "pantry";
		if (p.where === want) return void (p.fresh = false);
		p.where = want;
		const d = p.desk, s = p.spot;
		const to_corridor = [d.back.clone(), ...d.exit.map(V)];
		const to_spot = [...PANTRY_DOOR.map(V), ...s.via.map(V), new THREE.Vector3(s.x, 0, s.z)];
		if (want === "pantry") {
			p.path = [...to_corridor, ...to_spot];
			p.final = { rot: s.rot, seated: s.seated };
		} else {
			p.path = [...to_spot.slice(0, -1).reverse(), ...to_corridor.reverse(), d.seat.clone()];
			p.final = { rot: d.face, seated: true };
		}
		p.seated = false;
		if (p.fresh) {
			p.fresh = false;
			const last = p.path[p.path.length - 1];
			this.place(p, last.x, last.z, p.final.rot, p.final.seated);
		}
	}

	// ------------------------------------------------------------------ who is doing what

	occupants(room_key) {
		const out = [];
		for (const p of Object.values(this.people)) {
			const pos = p.path && p.path.length ? p.path[p.path.length - 1] : p.root.position;
			const r = room_at(pos.x, pos.z);
			if (r && r.key === room_key) out.push(p);
		}
		return out.sort((a, b) => (a.agent.sequence || 0) - (b.agent.sequence || 0));
	}

	render_team_soon() {
		clearTimeout(this._team_t);
		this._team_t = setTimeout(() => this.render_team(), 250);
	}

	render_team() {
		if (!this.team_open || !this.people) return;
		const working = Object.values(this.people).filter((p) => p.state === "working").length;
		const order = ["sales", "dev", "ceo", "cto", "hr", "pantry", "entrance", "toilet"];
		const rows = order.map((k) => ROOMS.find((r) => r.key === k)).map((r) => {
			const ppl = this.occupants(r.key);
			const ceo = r.key === "ceo" ? `<div class="who" data-goroom="ceo"><i style="background:#1f2329"></i><b>${esc(this.ceo.name || __("CEO"))} · ${__("CEO")}</b><span class="act">${__("You")}</span></div>` : "";
			const list = ppl
				.map(
					(p) => `<div class="who" data-agent="${esc(p.agent.name)}"><i style="background:${hex(STATE_COLOR[p.state])}"></i><b>${esc(p.agent.agent_name)}</b>
						<span class="act">${esc(p.activity || this.state_label(p.state))}</span></div>`
				)
				.join("");
			const count = ppl.length + (ceo ? 1 : 0);
			return `<div class="room"><div data-goroom="${r.key}">${esc(__(r.name))} <span>${count ? count : __("empty")}</span></div>${ceo}${list || (ceo ? "" : `<div class="empty">${r.key === "dev" || r.key === "hr" || r.key === "cto" ? __("No AI agent assigned") : __("No one here right now")}</div>`)}</div>`;
		}).join("");
		this.$team.html(`<h6>${__("Who is doing what")} · ${__("{0} working", [working])}</h6>${rows}`);
	}

	focus_agent(name) {
		const p = this.people[name];
		if (!p) return;
		if (this.mode === "visit" || this.mode === "list") this.set_mode("3d");
		this.show_card(p);
		this.focus(p);
	}

	// ------------------------------------------------------------------ wall display

	draw_screen() {
		const s = (this.data && this.data.stats) || {};
		const g = this.screen_canvas.getContext("2d");
		const W = this.screen_canvas.width, H = this.screen_canvas.height;
		g.fillStyle = "#0f1318";
		g.fillRect(0, 0, W, H);
		g.fillStyle = "#e8eaed";
		g.font = "600 38px Inter, system-ui, sans-serif";
		g.fillText(__("Sales pipeline · today"), 56, 82);
		g.fillStyle = "#8a919b";
		g.font = "400 26px Inter, system-ui, sans-serif";
		const stamp = moment().format("ddd D MMM, HH:mm") + (s.dry_run ? "   ·   " + __("Dry run") : "");
		g.fillText(stamp, W - 56 - g.measureText(stamp).width, 82);
		g.fillStyle = "#262b33";
		g.fillRect(56, 108, W - 112, 2);
		const tiles = [
			[`${s.qualified_today ?? 0} / ${s.daily_target ?? 10}`, __("Qualified vs target")],
			[s.companies_found || 0, __("Discovered")],
			[s.hot || 0, __("Hot leads")],
			[s.drafts_pending_approval || 0, __("Awaiting approval")],
			[s.emails_sent_in_period || 0, __("Sent")],
			["$" + Number(s.spent_today_usd || 0).toFixed(2), __("AI spend")],
		];
		const cw = (W - 112) / 3, ch = (H - 170) / 2;
		tiles.forEach(([v, l], i) => {
			const x = 56 + (i % 3) * cw, y = 130 + Math.floor(i / 3) * ch;
			if (i % 3) {
				g.fillStyle = "#262b33";
				g.fillRect(x, y + 20, 2, ch - 60);
			}
			g.fillStyle = i === 3 && v ? "#e5a03a" : "#f2f3f5";
			g.font = "600 110px Inter, system-ui, sans-serif";
			g.fillText(String(v), x + 28, y + 145);
			g.fillStyle = "#8a919b";
			g.font = "400 30px Inter, system-ui, sans-serif";
			g.fillText(l, x + 30, y + 195);
		});
		const pct = Math.min(1, (s.qualified_today || 0) / Math.max(1, s.daily_target || 10));
		g.fillStyle = "#262b33";
		g.fillRect(56, H - 34, W - 112, 6);
		g.fillStyle = "#3987e5";
		g.fillRect(56, H - 34, (W - 112) * pct, 6);
		this.screen_tex.needsUpdate = true;
	}

	// ------------------------------------------------------------------ banner, card, list

	render_banner() {
		if (this.replaying) return;
		const d = this.data || {};
		$(this.page.body).find(".live-dot").css("background", "#1f8a4c");
		const sim = (d.stats || {}).simulation ? " · " + __("SIMULATION (sample data)") : "";
		this.$banner.text((d.active_run ? __("Live · run {0} in progress", [d.active_run]) : d.office_hours ? __("Live · office hours") : __("Live · after hours, idle agents are in the pantry")) + sim);
	}

	show_card(p) {
		if (!p || !p.agent) return;
		const a = p.agent, t = a.today || {};
		const pending = ((this.data || {}).pending_by_agent || {})[a.name] || 0;
		const room = room_at(p.root.position.x, p.root.position.z);
		this.$card
			.html(
				`<span class="x">×</span>
				<div class="muted" style="font-size:11px;letter-spacing:.05em">${esc(a.agent_code || "")} · ${esc(room ? __(room.name) : "")}</div>
				<h5>${esc(a.agent_name)}</h5>
				<div class="muted" style="margin-bottom:8px">${esc(a.agent_role || a.description || "")}</div>
				<div class="row-kv"><span>${__("Status")}</span><span class="hq3-state"><i class="hq3-dot" style="background:${hex(STATE_COLOR[p.state])}"></i>${this.state_label(p.state)}${a.enabled ? "" : " · " + __("disabled")}</span></div>
				${p.activity ? `<div class="row-kv"><span>${__("Doing")}</span><span style="text-align:right;max-width:180px">${esc(p.activity)}</span></div>` : ""}
				<div class="row-kv"><span>${__("Today")}</span><span>✓ ${t.Completed || 0} · ✗ ${t.Failed || 0}</span></div>
				<div class="acts">
					<button class="btn btn-xs btn-default" data-go="agent">${__("Open agent")}</button>
					<button class="btn btn-xs btn-default" data-go="tasks">${__("Tasks today")}</button>
					${pending ? `<button class="btn btn-xs btn-primary" data-go="approvals">${__("Review {0} draft(s)", [pending])}</button>` : ""}
				</div>`
			)
			.show();
		this.$card.find("[data-go]").on("click", (e) => {
			const go = $(e.currentTarget).attr("data-go");
			if (go === "agent") frappe.set_route("Form", "HQ Agent", a.name);
			if (go === "tasks") frappe.set_route("List", "HQ Agent Task", { agent: a.name, creation: [">=", frappe.datetime.get_today()] });
			if (go === "approvals") frappe.set_route("hq-outreach");
		});
	}

	render_list() {
		const rows = Object.values(this.people)
			.sort((x, y) => (x.agent.sequence || 0) - (y.agent.sequence || 0))
			.map((p) => {
				const t = p.agent.today || {};
				const room = p.root ? room_at(p.root.position.x, p.root.position.z) : null;
				return `<tr class="r" data-agent="${esc(p.agent.name)}">
					<td>${esc(p.agent.agent_code || "")} <b>${esc(p.agent.agent_name)}</b><div class="text-muted small">${esc(p.agent.agent_role || "")}</div></td>
					<td><span class="hq3-state"><i class="hq3-dot" style="background:${hex(STATE_COLOR[p.state])}"></i>${this.state_label(p.state)}</span></td>
					<td>${esc(p.activity || "")}</td>
					<td>${esc(room ? __(room.name) : __("Sales Team"))}</td>
					<td>✓ ${t.Completed || 0} · ✗ ${t.Failed || 0}</td>
				</tr>`;
			})
			.join("");
		this.$list.html(`<table><thead><tr><th>${__("Agent")}</th><th>${__("Status")}</th><th>${__("Doing")}</th><th>${__("Where")}</th><th>${__("Today")}</th></tr></thead><tbody>${rows}</tbody></table>`);
		this.$list.find("tr.r").on("click", (e) => frappe.set_route("Form", "HQ Agent", $(e.currentTarget).attr("data-agent")));
	}

	// ------------------------------------------------------------------ visit (guided tour or free walk at eye level)

	start_visit(guided) {
		this.$card.hide();
		this.controls.enabled = false;
		this.cam_tween = null;
		const start = VISIT[0].p;
		this.walk = { pos: new THREE.Vector3(start[0], EYE, start[1]), yaw: 0, pitch: -0.05, guided, node: 1, dwell: 0, paused: false, stop: null };
		this.$legend.hide();
		this.$pad.css("display", guided ? "none" : "grid");
		this.$visit.show();
		this.render_visit();
		this.$canvas_host.trigger("focus");
	}

	end_visit() {
		this.walk = null;
		this.controls.enabled = true;
		this.$visit.hide();
		this.$pad.hide();
		this.$legend.show();
		this.camera.position.set(this.camera.position.x, Math.max(this.camera.position.y, 8), this.camera.position.z);
	}

	visit_stops() {
		return VISIT.map((n, i) => ({ ...n, i })).filter((n) => n.stop);
	}

	visit_jump(delta) {
		const w = this.walk;
		const stops = this.visit_stops();
		const cur = stops.findIndex((s) => s.i >= (w.stop ? w.stop.i : w.node));
		const target = stops[Math.max(0, Math.min(stops.length - 1, (cur < 0 ? 0 : cur) + delta))];
		w.pos.set(target.p[0], EYE, target.p[1]);
		w.node = target.i;
		w.dwell = 0;
		w.stop = null;
	}

	render_visit() {
		const w = this.walk;
		if (!w) return;
		const where = room_at(w.pos.x, w.pos.z);
		const key = w.guided && w.stop ? w.stop.stop : where && where.key;
		const r = ROOMS.find((x) => x.key === key);
		const stops = this.visit_stops();
		const idx = w.stop ? stops.findIndex((s) => s.i === w.stop.i) + 1 : 0;
		const ppl = r ? this.occupants(r.key) : [];
		const occ = [
			...(r && r.key === "ceo" ? [`<div><i style="background:#1f2329"></i><b>${esc(this.ceo.name)}</b><span>${__("CEO")}</span></div>`] : []),
			...ppl.map((p) => `<div><i style="background:${hex(STATE_COLOR[p.state])}"></i><b>${esc(p.agent.agent_name)}</b><span>${esc(p.activity || this.state_label(p.state))}</span></div>`),
		].join("");
		const html = `
			<div class="hd"><b>${r ? esc(__(r.name)) : w.guided ? __("Walking…") : __("Corridor")}</b>
				<span>${r ? Math.round((r.x2 - r.x1) * (r.z2 - r.z1) * SQFT) + " sq ft" : ""}${w.guided && idx ? ` · ${__("Stop {0} of {1}", [idx, stops.length])}` : ""}</span></div>
			<div class="ds">${r ? esc(__(r.info)) : __("Use the corridor and the central walkway to reach every room.")}</div>
			${r ? `<div class="occ">${occ || `<span class="text-muted">${r.key === "dev" || r.key === "hr" || r.key === "cto" ? __("No AI agent is assigned to this room.") : __("No one here right now.")}</span>`}</div>` : ""}
			<div class="ctl">
				${w.guided
					? `<button class="btn btn-xs btn-default" data-v="prev">‹ ${__("Previous")}</button>
					   <button class="btn btn-xs btn-default" data-v="pause">${w.paused ? __("Resume") : __("Pause")}</button>
					   <button class="btn btn-xs btn-primary" data-v="next">${__("Next")} ›</button>
					   <span class="sp"></span><button class="btn btn-xs btn-default" data-v="free">${__("Walk freely")}</button>`
					: `<span class="text-muted small"><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> / <kbd>↑</kbd><kbd>↓</kbd> ${__("move")} · <kbd>←</kbd><kbd>→</kbd> ${__("turn")} · ${__("drag to look")}</span>
					   <span class="sp"></span><button class="btn btn-xs btn-default" data-v="guided">${__("Guided visit")}</button>`}
				<button class="btn btn-xs btn-default" data-v="exit">${__("Exit visit")}</button>
			</div>`;
		if (this._visit_html !== html) {
			this._visit_html = html;
			this.$visit.html(html);
			this.$visit.find("[data-v]").on("click", (e) => {
				const v = e.currentTarget.dataset.v;
				if (v === "exit") return this.set_mode("3d");
				if (v === "next") this.visit_jump(1);
				if (v === "prev") this.visit_jump(-1);
				if (v === "pause") this.walk.paused = !this.walk.paused;
				if (v === "free") {
					this.walk.guided = false;
					this.$pad.css("display", "grid");
				}
				if (v === "guided") this.start_visit(true);
				this.render_visit();
				this.$canvas_host.trigger("focus");
			});
		}
	}

	blocked(x, z, r = 0.25) {
		if (x < PLAN.x1 - 1.5 || x > PLAN.x2 + 0.2 || z < PLAN.z1 + 0.2 || z > PLAN.z2 + 2.5) return true;
		return this.colliders.some((c) => x > c.x1 - r && x < c.x2 + r && z > c.z1 - r && z < c.z2 + r);
	}

	update_visit(dt) {
		const w = this.walk;
		if (w.guided) {
			const node = VISIT[w.node];
			if (!node) {
				w.paused = true;
			} else if (!w.paused) {
				const target = new THREE.Vector3(node.p[0], EYE, node.p[1]);
				const d = target.clone().sub(w.pos);
				d.y = 0;
				const dist = d.length();
				if (w.dwell > 0) {
					w.dwell -= dt;
					if (w.dwell <= 0) {
						w.stop = null;
						w.node++;
					}
				} else if (dist < 0.03) {
					if (node.stop) {
						w.stop = { ...node, i: w.node };
						w.dwell = 6;
					} else w.node++;
				} else {
					w.pos.add(d.multiplyScalar(Math.min(1, (1.4 * dt) / dist)));
					const want = Math.atan2(-(target.x - w.pos.x), -(target.z - w.pos.z));
					if (dist > 0.2) w.yaw += Math.atan2(Math.sin(want - w.yaw), Math.cos(want - w.yaw)) * Math.min(1, dt * 3);
				}
				if (w.stop) {
					const L = w.stop.look;
					const want = Math.atan2(-(L[0] - w.pos.x), -(L[2] - w.pos.z));
					w.yaw += Math.atan2(Math.sin(want - w.yaw), Math.cos(want - w.yaw)) * Math.min(1, dt * 2.5);
					w.pitch += (Math.atan2(L[1] - EYE, Math.hypot(L[0] - w.pos.x, L[2] - w.pos.z)) - w.pitch) * Math.min(1, dt * 2.5);
				}
			}
		} else {
			const k = this.keys;
			const fwd = (k.KeyW || k.ArrowUp ? 1 : 0) - (k.KeyS || k.ArrowDown ? 1 : 0);
			const side = (k.KeyD ? 1 : 0) - (k.KeyA ? 1 : 0);
			w.yaw += ((k.ArrowLeft ? 1 : 0) - (k.ArrowRight ? 1 : 0)) * dt * 1.8;
			if (fwd || side) {
				const sp = (k.ShiftLeft || k.ShiftRight ? 2.6 : 1.5) * dt;
				const dx = (-Math.sin(w.yaw) * fwd + Math.cos(w.yaw) * side) * sp;
				const dz = (-Math.cos(w.yaw) * fwd - Math.sin(w.yaw) * side) * sp;
				if (!this.blocked(w.pos.x + dx, w.pos.z)) w.pos.x += dx;
				if (!this.blocked(w.pos.x, w.pos.z + dz)) w.pos.z += dz;
			}
		}
		const look = new THREE.Vector3(-Math.sin(w.yaw) * Math.cos(w.pitch), Math.sin(w.pitch), -Math.cos(w.yaw) * Math.cos(w.pitch));
		this.camera.position.copy(w.pos);
		this.camera.lookAt(w.pos.clone().add(look));
		if (!this._visit_tick || performance.now() - this._visit_tick > 300) {
			this._visit_tick = performance.now();
			this.render_visit();
		}
	}

	// ------------------------------------------------------------------ interaction

	bind_events() {
		const el = this.renderer.domElement;
		const ray = new THREE.Raycaster();
		const ndc = new THREE.Vector2();
		let down = null, drag = null;
		const pick = (e) => {
			const r = el.getBoundingClientRect();
			ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
			ray.setFromCamera(ndc, this.camera);
			const targets = [...this.clickables];
			Object.values(this.people).forEach((p) => p.root.traverse((o) => o.isMesh && o.userData.agent && targets.push(o)));
			const hit = ray.intersectObjects(targets, false)[0];
			return hit ? hit.object.userData : null;
		};
		el.addEventListener("pointerdown", (e) => {
			down = { x: e.clientX, y: e.clientY };
			if (this.walk) drag = { x: e.clientX, y: e.clientY, yaw: this.walk.yaw, pitch: this.walk.pitch };
		});
		window.addEventListener("pointerup", () => (drag = null));
		el.addEventListener("pointermove", (e) => {
			if (this.walk && drag && e.buttons) {
				this.walk.yaw = drag.yaw + (e.clientX - drag.x) * 0.005;
				this.walk.pitch = Math.max(-0.9, Math.min(0.6, drag.pitch + (e.clientY - drag.y) * 0.004));
				return;
			}
			if (e.buttons || performance.now() - (this._hover || 0) < 80) return;
			this._hover = performance.now();
			el.style.cursor = this.walk ? "grab" : pick(e) ? "pointer" : "grab";
		});
		el.addEventListener("pointerup", (e) => {
			if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) return;
			const hit = pick(e);
			if (!hit) return this.$card.hide();
			if (hit.kind === "screen") return frappe.set_route("hq-overview");
			if (hit.agent && this.people[hit.agent]) {
				const p = this.people[hit.agent];
				this.show_card(p);
				if (!this.walk) this.focus(p);
			}
		});
		const typing = (e) => /input|textarea|select/i.test((e.target && e.target.tagName) || "") || (e.target && e.target.isContentEditable);
		document.addEventListener("keydown", (e) => {
			if (!this.walk || typing(e) || !this.is_visible()) return;
			if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space"].includes(e.code)) e.preventDefault();
			if (this.walk.guided && e.code === "ArrowRight") return this.visit_jump(1);
			if (this.walk.guided && e.code === "ArrowLeft") return this.visit_jump(-1);
			if (e.code === "Escape") return this.set_mode("3d");
			this.keys[e.code] = true;
		});
		document.addEventListener("keyup", (e) => (this.keys[e.code] = false));
		frappe.realtime.on("hq_agent_event", (d) => {
			if (this.replaying || !this.data) return;
			this.apply_event(d);
			if (d.type === "run" || (d.type === "task" && d.status !== "Running")) this.refresh_soon();
		});
	}

	refresh_soon() {
		clearTimeout(this._refresh_t);
		this._refresh_t = setTimeout(() => this.refresh(), 2500);
	}

	apply_event(d) {
		const p = this.people[d.agent];
		if (!p) return;
		if (d.type === "task") {
			if (d.status === "Running") this.set_state(p, "working", p.activity || __("Working"));
			else if (d.status === "Failed") this.set_state(p, "failed", __("Task failed"));
			else this.set_state(p, "idle", __("Available"));
		} else if (d.type === "log") {
			if (d.step_type === "Info" && /^Task (Completed|Skipped)/.test(d.snippet || "")) return this.set_state(p, "idle", __("Available"));
			if (d.step_type === "Info" && /^Task Failed/.test(d.snippet || "")) return this.set_state(p, "failed", __("Task failed"));
			if (d.step_type === "Error") return this.set_state(p, "failed", activity_from_log(d));
			if (d.step_type === "Milestone") return this.set_state(p, p.state === "idle" ? "working" : p.state, (d.snippet || "").slice(0, 70));
			this.set_state(p, "working", activity_from_log(d) || p.activity);
		}
		if (this.mode === "list") this.render_list();
	}

	focus(p, dur = 1400) {
		const t = p.root.position.clone().setY(1);
		const offset = this.camera.position.clone().sub(this.controls.target).setLength(5);
		offset.y = Math.max(offset.y, 2.6);
		this.fly_to(t.clone().add(offset), t, dur);
	}

	fly_to(pos, target, dur = 1400) {
		this.cam_tween = { p0: this.camera.position.clone(), t0: this.controls.target.clone(), p1: pos.clone(), t1: target.clone(), start: performance.now(), dur };
	}

	run_now() {
		frappe.call({ method: "savyant_hq.api.run_now", type: "POST" }).then((r) => {
			frappe.show_alert({ message: __("Run {0} started", [r.message]), indicator: "green" });
			this.refresh();
		});
	}

	// ------------------------------------------------------------------ replay

	stop_replay() {
		this.replay_token++;
		this.replaying = false;
		this.refresh();
	}

	replay(run) {
		run = run || this.run_field.get_value() || (((this.data && this.data.runs) || [])[0] || {}).name;
		if (!run) return frappe.msgprint(__("No run to replay yet. Click Run Now first."));
		frappe.call("savyant_hq.api.get_run_logs", { run }).then((r) => {
			const logs = (r.message || []).filter((l) => l.agent);
			if (!logs.length) return frappe.msgprint(__("This run has no recorded steps."));
			const token = ++this.replay_token;
			this.replaying = true;
			Object.values(this.people).forEach((p) => this.set_state(p, "idle", __("Available")));
			const first = frappe.datetime.str_to_obj(logs[0].creation);
			const last = frappe.datetime.str_to_obj(logs[logs.length - 1].creation);
			$(this.page.body).find(".live-dot").css("background", "#d08a12");
			this.$banner.text(__("Replay of {0}, {1} to {2} · sped up · not live", [moment(first).format("D MMM"), moment(first).format("HH:mm"), moment(last).format("HH:mm")]));
			const times = logs.map((l) => frappe.datetime.str_to_obj(l.creation).getTime());
			const factor = 60000 / Math.max(1, times[times.length - 1] - times[0]);
			let i = 0;
			const step = () => {
				if (token !== this.replay_token) return;
				if (i >= logs.length) {
					this.$banner.text(__("Replay of {0} finished", [run]));
					setTimeout(() => token === this.replay_token && this.stop_replay(), 5000);
					return;
				}
				const l = logs[i];
				this.apply_event({ type: "log", agent: l.agent, step_type: l.step_type, tool_name: l.tool_name, snippet: l.content });
				const gap = i + 1 < logs.length ? (times[i + 1] - times[i]) * factor : 0;
				i++;
				setTimeout(step, Math.min(1500, Math.max(60, gap)));
			};
			step();
		});
	}

	// ------------------------------------------------------------------ loop

	is_visible() {
		return !!this.wrapper.offsetParent && !document.hidden;
	}

	on_show() {
		this.resize();
		if (!this.replaying) this.refresh();
	}

	resize() {
		if (!this.renderer) return;
		const el = this.$canvas_host[0];
		const w = el.clientWidth, h = el.clientHeight;
		if (!w || !h) return;
		this.renderer.setSize(w, h, false);
		this.camera.aspect = w / h;
		this.camera.updateProjectionMatrix();
	}

	animate() {
		requestAnimationFrame(() => this.animate());
		const dt = Math.min(this.clock.getDelta(), 0.1);
		if (this.mode === "list" || !this.is_visible()) return;
		const now = performance.now();
		if (this.walk) {
			this.update_visit(dt);
		} else {
			if (this.cam_tween) {
				const tw = this.cam_tween;
				const k = Math.min(1, (now - tw.start) / tw.dur);
				const e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
				this.camera.position.lerpVectors(tw.p0, tw.p1, e);
				this.controls.target.lerpVectors(tw.t0, tw.t1, e);
				if (k >= 1) this.cam_tween = null;
			}
			this.controls.update();
		}
		const t = now / 1000;
		for (const p of Object.values(this.people)) this.animate_person(p, dt, t);
		this.animate_person(this.ceo, dt, t);
		this.renderer.render(this.scene, this.camera);
		this.update_labels();
	}

	pose(p, k, target) {
		const to = (o, v) => (o.rotation.x += (v - o.rotation.x) * k);
		p.body.position.y += (target.y - p.body.position.y) * k;
		p.legs.forEach((l, i) => {
			to(l.hip, target.hip[i]);
			to(l.knee, target.knee[i]);
		});
		p.arms.forEach((a, i) => {
			to(a.shoulder, target.shoulder[i]);
			to(a.elbow, target.elbow[i]);
		});
		to(p.head, target.head);
	}

	animate_person(p, dt, t) {
		const pos = p.root.position;
		const k = Math.min(1, dt * 7);
		if (p.path && p.path.length) {
			const target = p.path[0];
			const dir = target.clone().sub(pos);
			const dist = dir.length();
			const step = 1.25 * dt;
			if (dist <= step) {
				pos.copy(target);
				p.path.shift();
				if (!p.path.length && p.final) {
					p.rot = p.final.rot;
					p.seated = p.final.seated;
				}
			} else {
				pos.add(dir.multiplyScalar(step / dist));
				p.rot = Math.atan2(-(target.x - pos.x), -(target.z - pos.z));
			}
			let diff = p.rot - p.root.rotation.y;
			diff = Math.atan2(Math.sin(diff), Math.cos(diff));
			p.root.rotation.y += diff * Math.min(1, dt * 8);
			const s = Math.sin(t * 6.5 + p.phase);
			const bend = (v) => -Math.max(0, v) * 0.75;
			this.pose(p, Math.max(k, 0.5), {
				y: Math.abs(Math.cos(t * 6.5 + p.phase)) * 0.015,
				hip: [s * 0.42, -s * 0.42],
				knee: [bend(-s), bend(s)],
				shoulder: [-s * 0.32, s * 0.32],
				elbow: [0.25, 0.25],
				head: 0,
			});
			return;
		}
		let diff = p.rot - p.root.rotation.y;
		diff = Math.atan2(Math.sin(diff), Math.cos(diff));
		p.root.rotation.y += diff * Math.min(1, dt * 6);
		if (p.seated) {
			const typing = p.state === "working";
			const tap = (o) => (typing ? Math.sin(t * 10 + p.phase + o) * 0.04 : 0);
			this.pose(p, k, {
				y: -0.45,
				hip: [Math.PI / 2, Math.PI / 2],
				knee: [-Math.PI / 2 + 0.05, -Math.PI / 2 - 0.05],
				shoulder: typing ? [0.45, 0.45] : [0.2, 0.15],
				elbow: typing ? [1.05 + tap(0), 1.05 + tap(1.6)] : [0.9, 0.8],
				head: typing ? 0.12 : 0.02 + Math.sin(t * 0.4 + p.phase) * 0.04,
			});
		} else {
			const sway = Math.sin(t * 0.9 + p.phase) * 0.02;
			this.pose(p, k, { y: 0, hip: [sway, -sway], knee: [0, 0], shoulder: [0.08, 0.02], elbow: [0.35, 0.12], head: 0.02 });
		}
	}

	update_labels() {
		const w = this.renderer.domElement.clientWidth, h = this.renderer.domElement.clientHeight;
		const v = new THREE.Vector3();
		const project = (el, world, html, show = true) => {
			v.copy(world).project(this.camera);
			const visible = show && html && v.z < 1 && v.z > -1 && Math.abs(v.x) < 1.1 && Math.abs(v.y) < 1.1;
			if (!visible) {
				if (el.style.display !== "none") el.style.display = "none";
				return;
			}
			if (el.style.display === "none") el.style.display = "";
			if (el._html !== html) {
				el.innerHTML = html;
				el._html = html;
			}
			el.style.transform = `translate(${((v.x + 1) / 2) * w}px, ${((1 - v.y) / 2) * h}px)`;
			el.style.zIndex = String(1000 - Math.round(v.z * 1000));
		};
		const head = new THREE.Vector3();
		for (const p of Object.values(this.people)) {
			const busy = p.state !== "idle";
			p.head.getWorldPosition(head);
			head.y += 0.3;
			const near = this.camera.position.distanceTo(p.root.position) < (this.walk ? 9 : 16) || p.where === "desk";
			const dot = `<i style="background:${hex(STATE_COLOR[p.state])}"></i>`;
			const show = this.walk ? this.camera.position.distanceTo(p.root.position) < 9 : busy || (this.names && near);
			const html = show ? `<div class="hq3-tag"><span class="n">${dot}${esc(p.agent.agent_name)}</span>${busy && p.activity ? `<span class="a">${esc(p.activity)}</span>` : ""}</div>` : "";
			project(p.label, head, html);
		}
		this.ceo.head.getWorldPosition(head);
		head.y += 0.3;
		project(this.ceo.label, head, this.names && this.ceo.name ? `<div class="hq3-tag ceo"><span class="n">${esc(this.ceo.name)} · ${__("CEO")}</span></div>` : "");
		for (const r of this.room_els) project(r.el, r.pos, r.html, this.room_labels && !this.walk);
	}
}

frappe.provide("savyant_hq");
savyant_hq.HQOffice = HQOffice;
