"""Claude Messages API client (official `anthropic` SDK) with a tool-use loop.

The loop ends when the agent calls its `submit_result` tool (or stops calling tools). The API key is read
from HQ Settings (encrypted Password field) and never logged or returned to the browser.
"""

import json
import time

import anthropic
import frappe

from savyant_hq.ai import cost_manager, model_manager
from savyant_hq.ai.token_tracker import Usage
from savyant_hq.utils import truncate

FALLBACK_BETA = "server-side-fallback-2026-07-01"
SUBMIT_TOOL = "submit_result"


class ClaudeAPIError(Exception):
	"""Non-retryable API problem (bad request, auth, refusal, missing key)."""


class ConfigError(ClaudeAPIError):
	"""Setup problem, not an agent failure: missing or invalid key, no access, unknown model."""


class TransientAPIError(ClaudeAPIError):
	"""Retryable: rate limit, overload, server or connection error."""


def get_client(settings):
	api_key = settings.get_password("anthropic_api_key", raise_exception=False)
	if not api_key:
		raise ConfigError("Anthropic API key is not set in HQ Settings")
	return anthropic.Anthropic(api_key=api_key, max_retries=3, timeout=600)


def create_message(client, params: dict, use_fallback: bool) -> dict:
	"""One Messages API call. Returns the response as a plain dict. Tests replace this function."""
	try:
		if use_fallback:
			resp = client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **params)
		else:
			resp = client.messages.create(**params)
	except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
		raise TransientAPIError(f"{type(e).__name__}: {str(e)[:500]}") from e
	except anthropic.APIStatusError as e:
		if e.status_code in (408, 409, 429, 529) or e.status_code >= 500:
			raise TransientAPIError(f"Claude API {e.status_code}: {str(e.message)[:500]}") from e
		cls = ConfigError if e.status_code in (401, 403, 404) else ClaudeAPIError
		raise cls(f"Claude API {e.status_code}: {str(e.message)[:800]}") from e
	return resp.model_dump(mode="json", exclude_none=True)


_INTERNAL_BEFORE_FALLBACK = {"thinking", "redacted_thinking", "tool_use"}


def echo_content(content: list) -> list:
	"""Assistant content to send back next turn.

	After a mid-output fallback, blocks of the declined attempt that precede the final `fallback` block
	(thinking, tool_use, unpaired server_tool_use, unknown internal blocks) are omitted; the `fallback`
	block stays where it appeared. Everything else is echoed unchanged.
	"""
	last_fb = max((i for i, b in enumerate(content) if b.get("type") == "fallback"), default=-1)
	if last_fb <= 0:
		return content
	known = {"text", "fallback", "server_tool_use", "web_search_tool_result", "web_fetch_tool_result"}
	result_ids = {b.get("tool_use_id") for b in content[:last_fb] if b.get("type", "").endswith("_tool_result")}
	out = []
	for i, b in enumerate(content):
		t = b.get("type")
		if i < last_fb:
			if t in _INTERNAL_BEFORE_FALLBACK or t not in known:
				continue
			if t == "server_tool_use" and b.get("id") not in result_ids:
				continue
		out.append(b)
	return out


def run_tool_loop(
	*,
	settings,
	model,
	system,
	user_message,
	tools,
	execute_tool,
	on_event,
	max_iterations=16,
	max_tokens=16000,
	effort=None,
	temperature=None,
):
	"""Run one agent task. Returns (submitted_result or None, final_text, usage).

	execute_tool(name, input) -> JSON-serialisable result; raising ValueError returns an error to Claude.
	on_event(kind, payload) is called for every LLM turn / tool call / tool result.
	"""
	simulated = model == "simulation"
	if simulated:
		from savyant_hq.ai import simulator
	elif model_manager.is_gemini(model):
		from savyant_hq.ai import gemini_client

		return gemini_client.run_tool_loop(
			settings=settings, model=model, system=system, user_message=user_message, tools=tools, execute_tool=execute_tool,
			on_event=on_event, max_iterations=max_iterations, max_tokens=max_tokens, effort=effort, temperature=temperature,
		)

	client = None if simulated else get_client(settings)
	use_fallback = not simulated and bool(frappe.utils.cint(settings.enable_refusal_fallback)) and model_manager.supports_fallback(model)
	messages = [{"role": "user", "content": user_message}]
	usage = Usage()
	final_text, submitted, reminded = "", None, False
	expects_submit = any(t.get("name") == SUBMIT_TOOL for t in tools or [])

	params = {"model": model, "max_tokens": max_tokens, "system": system, "cache_control": {"type": "ephemeral"}}
	if tools:
		params["tools"] = tools
	if effort:
		params["output_config"] = {"effort": effort}
	if temperature is not None:
		params["temperature"] = temperature

	limit = max(1, int(max_iterations))
	for step in range(limit):
		if cost_manager.hard_limit_reached(settings, cost_manager.estimate_cost(settings, model, usage)):
			err = cost_manager.BudgetExceeded("Stopped mid-task: the day is 25% over the AI budget")
			err.usage = usage
			raise err

		started = time.monotonic()
		resp = (simulator.create_message if simulated else create_message)(client, {**params, "messages": messages}, use_fallback)
		u = resp.get("usage") or {}
		before = Usage()
		before.add(u)
		usage.add(u)

		content = resp.get("content") or []
		messages.append({"role": "assistant", "content": echo_content(content)})
		text = "\n".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
		if text:
			final_text = text
		on_event(
			"llm",
			{
				"text": text,
				"tokens_in": before.total_input,
				"tokens_out": before.output_tokens,
				"duration_ms": int((time.monotonic() - started) * 1000),
				"model": resp.get("model"),
			},
		)
		for b in content:
			if b.get("type") == "server_tool_use":
				on_event("tool_call", {"name": b.get("name"), "input": b.get("input")})
			if b.get("type") == "fallback":
				on_event("info", {"text": f"Fallback: {json.dumps(b, default=str)[:300]}"})

		stop = resp.get("stop_reason")
		if stop == "refusal":
			details = resp.get("stop_details") or {}
			raise ClaudeAPIError(f"Claude declined the request (category: {details.get('category') or 'unspecified'})")
		if stop == "pause_turn":
			continue  # long server-side tool turn paused; send it back so Claude continues
		if stop == "tool_use":
			results = []
			for b in content:
				if b.get("type") != "tool_use":
					continue
				name, args = b.get("name"), b.get("input") or {}
				on_event("tool_call", {"name": name, "input": args})
				t0 = time.monotonic()
				is_error = False
				try:
					out = execute_tool(name, args)
					if name == SUBMIT_TOOL and isinstance(out, dict) and out.get("accepted"):
						submitted = out["data"]
				except Exception as e:
					is_error = True
					out = {"error": str(e)[:1500]}
				out_text = truncate(json.dumps(out, default=str, ensure_ascii=False), 25000)
				on_event("tool_result", {"name": name, "result": out_text, "is_error": is_error, "duration_ms": int((time.monotonic() - t0) * 1000)})
				results.append({"type": "tool_result", "tool_use_id": b["id"], "content": out_text, "is_error": is_error})
			if expects_submit and submitted is None and step >= limit - 3:
				# close to the step limit: ask for the result now instead of ending with nothing
				results.append({"type": "text", "text": f"Only {limit - step - 1} step(s) left. Call submit_result now with what you have verified so far (an empty list with a shortfall note is acceptable)."})
			messages.append({"role": "user", "content": results})
			if submitted is not None:
				return submitted, final_text, usage
			continue
		if stop == "max_tokens":
			messages.append({"role": "user", "content": "Your reply was cut off. Call submit_result now with a shorter result."})
			continue
		# end_turn without submitting: remind once, then give up
		if expects_submit and not reminded:
			reminded = True
			messages.append({"role": "user", "content": "You have not called submit_result. Call it now with your final result."})
			continue
		return submitted, final_text, usage

	return submitted, (final_text or "") + "\n[stopped: reached max tool iterations]", usage
