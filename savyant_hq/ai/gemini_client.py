"""Google Gemini provider (REST, generateContent with function calling).

Same contract as anthropic_client.run_tool_loop, so every agent, schema check and hard rule works unchanged.
The API key lives in HQ Settings (encrypted) and is sent only in the x-goog-api-key header.
"""

import json
import time
from urllib.parse import urlparse

import requests
from frappe.utils import cint

from savyant_hq.ai import cost_manager
from savyant_hq.ai.anthropic_client import SUBMIT_TOOL, ClaudeAPIError, ConfigError, TransientAPIError
from savyant_hq.ai.token_tracker import Usage
from savyant_hq.utils import truncate

API = "https://generativelanguage.googleapis.com/v1beta"
_KEEP = {"type", "description", "enum", "properties", "required", "items", "format", "nullable"}


def get_key(settings):
	key = settings.get_password("gemini_api_key", raise_exception=False)
	if not key:
		raise ConfigError("Gemini API key is not set in HQ Settings")
	return key


def _post(url, key, body, timeout=120):
	"""One HTTP call. Tests replace this function."""
	try:
		resp = requests.post(url, headers={"x-goog-api-key": key, "content-type": "application/json"}, data=json.dumps(body), timeout=timeout)
	except requests.RequestException as e:
		raise TransientAPIError(f"Gemini connection error: {str(e)[:300]}") from e
	if resp.status_code in (408, 429, 500, 502, 503, 504):
		raise TransientAPIError(f"Gemini API {resp.status_code}: {resp.text[:400]}")
	if resp.status_code in (401, 403, 404):
		raise ConfigError(f"Gemini API {resp.status_code}: {resp.text[:400]}")
	if resp.status_code >= 400:
		raise ClaudeAPIError(f"Gemini API {resp.status_code}: {resp.text[:800]}")
	return resp.json()


def to_gemini_schema(schema):
	"""JSON Schema -> the OpenAPI subset Gemini accepts (upper-case types, no unsupported keywords)."""
	if not isinstance(schema, dict):
		return {"type": "STRING"}
	out = {k: v for k, v in schema.items() if k in _KEEP}
	t = (schema.get("type") or "string").upper()
	if t == "OBJECT" and not schema.get("properties"):
		return {"type": "STRING", "description": (schema.get("description") or "") + " (JSON text)"}
	out["type"] = t
	if "properties" in out:
		out["properties"] = {k: to_gemini_schema(v) for k, v in out["properties"].items()}
	if "items" in out:
		out["items"] = to_gemini_schema(out["items"])
	return out


def function_declarations(tools):
	decls = []
	for t in tools or []:
		if t.get("type"):  # Anthropic server tools (web_search) have a type; Gemini gets search_web instead
			continue
		decls.append({"name": t["name"], "description": t.get("description", ""), "parameters": to_gemini_schema(t.get("input_schema") or {"type": "object", "properties": {}})})
	return decls


def _usage(u):
	return {"input_tokens": cint(u.get("promptTokenCount")), "output_tokens": cint(u.get("candidatesTokenCount")) + cint(u.get("thoughtsTokenCount"))}


def run_tool_loop(*, settings, model, system, user_message, tools, execute_tool, on_event, max_iterations=16, max_tokens=16000, effort=None, temperature=None):
	key = get_key(settings)
	url = f"{API}/models/{model}:generateContent"
	decls = function_declarations(tools)
	contents = [{"role": "user", "parts": [{"text": user_message}]}]
	usage = Usage()
	final_text, submitted, reminded = "", None, False
	expects_submit = any(d["name"] == SUBMIT_TOOL for d in decls)
	body = {"systemInstruction": {"parts": [{"text": system}]}, "generationConfig": {"maxOutputTokens": int(max_tokens)}}
	if decls:
		body["tools"] = [{"functionDeclarations": decls}]
		body["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}
	if temperature is not None:
		body["generationConfig"]["temperature"] = temperature

	limit = max(1, int(max_iterations))
	for step in range(limit):
		if cost_manager.hard_limit_reached(settings, cost_manager.estimate_cost(settings, model, usage)):
			err = cost_manager.BudgetExceeded("Stopped mid-task: the day is 25% over the AI budget")
			err.usage = usage
			raise err
		started = time.monotonic()
		resp = _post(url, key, {**body, "contents": contents})
		u = _usage(resp.get("usageMetadata") or {})
		usage.add(u)
		cand = (resp.get("candidates") or [{}])[0]
		content = cand.get("content") or {"role": "model", "parts": []}
		content.setdefault("role", "model")
		parts = content.get("parts") or []
		contents.append(content)  # echoed unchanged (keeps thought signatures)
		text = "\n".join(p.get("text", "") for p in parts if p.get("text") and not p.get("thought")).strip()
		if text:
			final_text = text
		on_event("llm", {"text": text, "tokens_in": u["input_tokens"], "tokens_out": u["output_tokens"], "duration_ms": int((time.monotonic() - started) * 1000), "model": model})

		calls = [p["functionCall"] for p in parts if p.get("functionCall")]
		finish = cand.get("finishReason")
		if calls:
			replies = []
			for c in calls:
				name, args = c.get("name"), c.get("args") or {}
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
				fr = {"name": name, "response": {"result": json.loads(out_text) if not out_text.endswith("[truncated]") and _is_json(out_text) else out_text}}
				if c.get("id"):
					fr["id"] = c["id"]
				replies.append({"functionResponse": fr})
			if submitted is not None:
				return submitted, final_text, usage
			if expects_submit and step >= limit - 3:
				replies.append({"text": f"Only {limit - step - 1} step(s) left. Call submit_result now with what you have verified so far."})
			contents.append({"role": "user", "parts": replies})
			continue
		if finish in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"):
			raise ClaudeAPIError(f"Gemini declined the request ({finish})")
		if finish == "MAX_TOKENS":
			contents.append({"role": "user", "parts": [{"text": "Your reply was cut off. Call submit_result now with a shorter result."}]})
			continue
		if expects_submit and not reminded:
			reminded = True
			contents.append({"role": "user", "parts": [{"text": "You have not called submit_result. Call it now with your final result."}]})
			continue
		return submitted, final_text, usage
	return submitted, (final_text or "") + "\n[stopped: reached max tool iterations]", usage


def _is_json(s):
	try:
		json.loads(s)
		return True
	except ValueError:
		return False


# ---------------------------------------------------------------- web search through Google Search grounding


def _resolve(uri, title):
	"""Grounding links are Google redirect URLs; follow one hop to get the real page URL."""
	if "grounding-api-redirect" not in (uri or ""):
		return uri
	try:
		r = requests.get(uri, allow_redirects=False, timeout=8, headers={"User-Agent": "Mozilla/5.0 SavyantHQ"})
		loc = r.headers.get("location")
		if loc and urlparse(loc).scheme in ("http", "https"):
			return loc
	except requests.RequestException:
		pass
	return f"https://{title}" if title and "." in title and " " not in title else uri


SEARCH_BLOCK_KEY = "hq_gemini_search_unavailable"


def grounded_search(settings, query, count=10, country=None):
	import frappe

	blocked = frappe.cache.get_value(SEARCH_BLOCK_KEY)
	if blocked:
		raise ValueError(f"Web search is unavailable right now ({blocked}). Do not call search_web again in this task; use the registries and company websites (fetch_url) instead.")
	key = get_key(settings)
	model = (settings.get("gemini_fast_model") or settings.get("gemini_model") or "gemini-flash-lite-latest").strip()
	prompt = f"Search the web and list the most relevant results for: {query}" + (f" (country: {country})" if country else "") + ". For each result give the page title, a one-line factual snippet and the date if shown."
	try:
		resp = _post(f"{API}/models/{model}:generateContent", key, {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}, timeout=90)
	except TransientAPIError as e:
		if "429" in str(e) and ("quota" in str(e).lower() or "RESOURCE_EXHAUSTED" in str(e)):
			frappe.cache.set_value(SEARCH_BLOCK_KEY, "Google Search grounding quota exceeded for this Gemini key", expires_in_sec=3600)
			raise ValueError("Web search is unavailable: the Google Search grounding quota for this Gemini key is used up. Do not call search_web again; use the registries and company websites (fetch_url) instead.") from e
		raise
	cand = (resp.get("candidates") or [{}])[0]
	summary = "\n".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [])
	chunks = (cand.get("groundingMetadata") or {}).get("groundingChunks") or []
	results = []
	for ch in chunks[: max(1, min(int(count or 10), 15))]:
		web = ch.get("web") or {}
		results.append({"title": web.get("title"), "url": _resolve(web.get("uri"), web.get("title")), "snippet": "", "published": None})
	return {"results": results, "summary": truncate(summary, 4000), "note": "Results from Google Search grounding; open a URL with fetch_url before citing it."}


def ping(settings, model):
	"""A one-token request to prove the model really answers for this key (lists can include retired models)."""
	try:
		_post(f"{API}/models/{model}:generateContent", get_key(settings), {"contents": [{"role": "user", "parts": [{"text": "ping"}]}], "generationConfig": {"maxOutputTokens": 1}}, timeout=60)
		return True, ""
	except ClaudeAPIError as e:
		return False, str(e)[:300]


def list_models(settings):
	key = get_key(settings)
	try:
		resp = requests.get(f"{API}/models", headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=30)
	except requests.RequestException as e:
		raise TransientAPIError(str(e)[:300]) from e
	if resp.status_code >= 400:
		raise (ConfigError if resp.status_code in (400, 401, 403) else ClaudeAPIError)(f"Gemini API {resp.status_code}: {resp.text[:300]}")
	return [m["name"].split("/", 1)[-1] for m in resp.json().get("models", []) if "generateContent" in (m.get("supportedGenerationMethods") or [])]
