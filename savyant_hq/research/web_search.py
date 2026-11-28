"""Web search provider adapters. Agents call `search_web` (or Claude's own server-side web search);
changing the provider in HQ Settings needs no change to agent logic.
"""

import frappe
import requests
from frappe.utils import cint


class SearchProvider:
	name = "base"
	server_side = False  # True: Claude runs the search itself (no client tool needed)

	def search(self, query: str, count: int = 10, country: str | None = None) -> list[dict]:
		raise NotImplementedError


class ClaudeWebSearch(SearchProvider):
	name = "Claude Web Search"
	server_side = True


class DisabledSearch(SearchProvider):
	name = "Disabled"

	def search(self, query, count=10, country=None):
		raise ValueError("Web search is disabled in HQ Settings")


class BraveSearch(SearchProvider):
	name = "Brave Search"

	def __init__(self, key):
		self.key = key

	def search(self, query, count=10, country=None):
		params = {"q": query, "count": max(1, min(cint(count) or 10, 20))}
		if country and len(country) == 2:
			params["country"] = country.lower()
		resp = requests.get(
			"https://api.search.brave.com/res/v1/web/search",
			params=params,
			headers={"X-Subscription-Token": self.key, "Accept": "application/json"},
			timeout=30,
		)
		resp.raise_for_status()
		items = ((resp.json() or {}).get("web") or {}).get("results") or []
		return [{"title": i.get("title"), "url": i.get("url"), "snippet": i.get("description"), "published": i.get("age")} for i in items]


class SerpAPISearch(SearchProvider):
	name = "SerpAPI"

	def __init__(self, key):
		self.key = key

	def search(self, query, count=10, country=None):
		params = {"engine": "google", "q": query, "num": max(1, min(cint(count) or 10, 20)), "api_key": self.key}
		if country and len(country) == 2:
			params["gl"] = country.lower()
		resp = requests.get("https://serpapi.com/search.json", params=params, timeout=30)
		resp.raise_for_status()
		items = (resp.json() or {}).get("organic_results") or []
		return [{"title": i.get("title"), "url": i.get("link"), "snippet": i.get("snippet"), "published": i.get("date")} for i in items]


class GeminiGoogleSearch(SearchProvider):
	name = "Google Search (Gemini)"

	def __init__(self, settings):
		self.settings = settings

	def search(self, query, count=10, country=None):
		from savyant_hq.ai import gemini_client

		return gemini_client.grounded_search(self.settings, query, count, country)


_OVERRIDE = {}


def set_provider_override(provider: SearchProvider | None):
	"""Tests use this to plug in a mock provider."""
	_OVERRIDE["provider"] = provider


def get_provider(settings=None) -> SearchProvider:
	if _OVERRIDE.get("provider"):
		return _OVERRIDE["provider"]
	settings = settings or frappe.get_cached_doc("HQ Settings")
	name = settings.search_provider or "Claude Web Search"
	gemini = settings.get("ai_provider") == "Google Gemini"
	if name == "Google Search (Gemini)" or (gemini and name == "Claude Web Search"):
		return GeminiGoogleSearch(settings)
	if name == "Claude Web Search":
		return ClaudeWebSearch()
	if name == "Disabled":
		return DisabledSearch()
	key = settings.get_password("search_api_key", raise_exception=False)
	if not key:
		return DisabledSearch()
	return BraveSearch(key) if name == "Brave Search" else SerpAPISearch(key)
