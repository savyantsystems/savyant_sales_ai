"""Which Claude model, effort and limits an agent uses. Nothing is hard-coded: HQ Settings and HQ Agent decide."""

import re

from frappe.utils import cint, flt

# Models that accept the dynamic-filtering web search tool (web_search_20260209).
_NEW_WEB_SEARCH = re.compile(r"^claude-(fable|mythos|opus-5|sonnet-5|opus-4-[6-9]|sonnet-4-6)")
# Models that reject temperature/top_p/top_k (any non-default sampling value is a 400).
_NO_SAMPLING = re.compile(r"^claude-(fable|mythos|opus-5|sonnet-5|haiku-5|opus-4-[7-9])")
# Models where the server-side refusal fallback ("default" routing) is offered.
_FALLBACK = re.compile(r"^claude-(fable-5|mythos-5|opus-5-5|opus-5$|sonnet-5-5)")


def resolve_model(agent, settings) -> str:
	if (agent.custom_model or "").strip():
		return agent.custom_model.strip()
	tier = agent.model_tier or "Default"
	if settings.get("ai_provider") == "Google Gemini":
		field = {"Advanced": "gemini_advanced_model", "Fast": "gemini_fast_model"}.get(tier, "gemini_model")
		return (settings.get(field) or settings.get("gemini_model") or "gemini-flash-latest").strip()
	if tier == "Advanced":
		return (settings.advanced_model or settings.default_model or "").strip()
	if tier == "Fast":
		return (settings.fast_model or settings.default_model or "").strip()
	return (settings.default_model or "").strip()


def max_tokens_for(agent, settings) -> int:
	return cint(agent.max_tokens) or cint(settings.max_tokens) or 16000


def retry_limit_for(agent, settings) -> int:
	"""Agent value when set (> 0), otherwise the HQ Settings default."""
	return cint(agent.retry_limit) or cint(settings.retry_limit)


def temperature_for(agent, model):
	t = flt(agent.temperature)
	if not agent.temperature or _NO_SAMPLING.match(model or ""):
		return None
	return t


def web_search_tool(model, max_uses):
	kind = "web_search_20260209" if _NEW_WEB_SEARCH.match(model or "") else "web_search_20250305"
	return {"type": kind, "name": "web_search", "max_uses": max_uses}


def is_gemini(model) -> bool:
	return (model or "").startswith("gemini")


def supports_fallback(model) -> bool:
	return bool(_FALLBACK.match(model or ""))
