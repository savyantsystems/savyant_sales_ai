"""Minimal Claude Messages API client with a tool-use loop and budget control."""

import json
import time

import frappe
import requests
from frappe.utils import cint, flt, today

API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
RETRY_STATUS = {429, 500, 502, 503, 504, 529}


class BudgetExceeded(Exception):
	pass


class ClaudeAPIError(Exception):
	pass


def spent_today() -> float:
	return flt(frappe.db.sql("select coalesce(sum(est_cost), 0) from `tabHQ Agent Task` where creation >= %s", (today(),))[0][0])


def estimate_cost(settings, tokens_in, tokens_out, searches=0) -> float:
	return (
		tokens_in / 1e6 * flt(settings.price_input_per_mtok or 3)
		+ tokens_out / 1e6 * flt(settings.price_output_per_mtok or 15)
		+ searches / 1000 * flt(settings.price_web_search_per_1k or 10)
	)


def _call(payload, api_key):
	headers = {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION, "content-type": "application/json"}
	last = None
	for attempt in range(6):
		try:
			resp = requests.post(API_URL, headers=headers, data=json.dumps(payload), timeout=600)
		except requests.RequestException as e:
			last = str(e)
			time.sleep(min(60, 5 * 2**attempt))
			continue
		if resp.status_code in RETRY_STATUS:
			last = f"{resp.status_code}: {resp.text[:300]}"
			wait = cint(resp.headers.get("retry-after")) or 5 * 2**attempt
			time.sleep(min(wait, 90))
			continue
		if resp.status_code >= 400:
			raise ClaudeAPIError(f"Claude API error {resp.status_code}: {resp.text[:1000]}")
		return resp.json()
	raise ClaudeAPIError(f"Claude API: retries exhausted ({last})")


def run_tool_loop(
	*,
	settings,
	model,
	system,
	user_message,
	tools,
	execute_tool,
	on_event,
	max_iterations=14,
	max_tokens=4096,
	allow_over_budget=False,
):
	"""Run one agent until it stops calling tools.

	execute_tool(name, input) -> result (any JSON-serialisable value)
	on_event(kind, payload) is called for each LLM turn / tool call / tool result.
	Returns (final_text, usage dict).
	"""
	api_key = settings.get_password("anthropic_api_key", raise_exception=False)
	if not api_key:
		raise ClaudeAPIError("Anthropic API key is not set in HQ Settings")

	budget = flt(settings.daily_budget_usd)
	messages = [{"role": "user", "content": user_message}]
	usage = {"input_tokens": 0, "output_tokens": 0, "web_searches": 0}
	final_text = ""

	for _ in range(max(1, cint(max_iterations))):
		if budget and not allow_over_budget:
			running = estimate_cost(settings, usage["input_tokens"], usage["output_tokens"], usage["web_searches"])
			if spent_today() + running >= budget:
				err = BudgetExceeded(f"Daily budget of ${budget} reached")
				err.usage = usage
				raise err

		payload = {"model": model, "max_tokens": cint(max_tokens) or 4096, "system": system, "messages": messages}
		if tools:
			payload["tools"] = tools
		resp = _call(payload, api_key)

		u = resp.get("usage") or {}
		tin = cint(u.get("input_tokens")) + cint(u.get("cache_creation_input_tokens")) + cint(u.get("cache_read_input_tokens"))
		tout = cint(u.get("output_tokens"))
		searches = cint((u.get("server_tool_use") or {}).get("web_search_requests"))
		usage["input_tokens"] += tin
		usage["output_tokens"] += tout
		usage["web_searches"] += searches

		content = resp.get("content") or []
		messages.append({"role": "assistant", "content": content})

		text = "\n".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
		if text:
			final_text = text
		on_event("llm", {"text": text, "tokens_in": tin, "tokens_out": tout})
		for b in content:
			if b.get("type") == "server_tool_use":
				on_event("tool_call", {"name": b.get("name"), "input": b.get("input")})

		stop = resp.get("stop_reason")
		if stop == "tool_use":
			results = []
			for b in content:
				if b.get("type") != "tool_use":
					continue
				on_event("tool_call", {"name": b["name"], "input": b.get("input")})
				is_error = False
				try:
					out = execute_tool(b["name"], b.get("input") or {})
				except Exception as e:
					is_error = True
					out = {"error": str(e)[:1500]}
				out_text = json.dumps(out, default=str, ensure_ascii=False)
				if len(out_text) > 25000:
					out_text = out_text[:25000] + " ...[truncated]"
				on_event("tool_result", {"name": b["name"], "result": out_text, "is_error": is_error})
				results.append({"type": "tool_result", "tool_use_id": b["id"], "content": out_text, "is_error": is_error})
			messages.append({"role": "user", "content": results})
			continue
		if stop == "pause_turn":
			# A long server-side tool turn (web search) paused; send it back so Claude continues.
			continue
		return final_text, usage

	return (final_text or "") + "\n[stopped: reached max tool iterations]", usage
