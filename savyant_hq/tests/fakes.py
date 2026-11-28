"""Test doubles: a scripted Claude that answers by calling submit_result, and mock research.

No real API calls are made and no budget is consumed.
"""

import json
import re
from contextlib import ExitStack, contextmanager
from unittest import mock


class FakeClaude:
	"""handlers: {"AGENT-1": fn(user_message) -> dict, ...}. Each call returns a submit_result tool_use."""

	def __init__(self, handlers, usage=(1000, 200)):
		self.handlers = handlers
		self.calls = []
		self.usage = usage

	@staticmethod
	def role_of(system):
		m = re.search(r"ROLE: (Agent \d)", system or "")
		if m:
			return "AGENT-" + m.group(1)[-1]
		m = re.search(r"ROLE: ([A-Za-z\- ]+?) \(auxiliary\)", system or "")
		return m.group(1) if m else "UNKNOWN"

	def __call__(self, client, params, use_fallback):
		messages = params["messages"]
		role = self.role_of(params.get("system"))
		# Second turn (after our tool_result): finish the turn.
		if len(messages) > 1:
			last = messages[-1]["content"]
			if isinstance(last, list) and any("accepted" in (b.get("content") or "") for b in last if isinstance(b, dict)):
				return {"content": [{"type": "text", "text": "Done."}], "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 5}, "model": params["model"]}
		user = messages[0]["content"]
		self.calls.append({"role": role, "user": user, "model": params["model"], "tools": [t.get("name") for t in params.get("tools") or []]})
		handler = self.handlers.get(role)
		if handler is None:
			raise AssertionError(f"Unexpected Claude call for {role}")
		data = handler(user)
		return {
			"content": [{"type": "tool_use", "id": f"toolu_{len(self.calls)}", "name": "submit_result", "input": data}],
			"stop_reason": "tool_use",
			"usage": {"input_tokens": self.usage[0], "output_tokens": self.usage[1]},
			"model": params["model"],
		}


def task_input(user_message) -> dict:
	return json.loads(user_message.split("Task input (JSON):", 1)[1])


@contextmanager
def patched(fake, emails_on_pages=None, sendmail=None):
	"""Patch Claude, the email-on-page check and outgoing mail."""
	emails_on_pages = emails_on_pages or {}

	def email_on_page(email, url):
		return (email.lower() in emails_on_pages.get(url, set()), "mocked page check")

	with ExitStack() as stack:
		stack.enter_context(mock.patch("savyant_hq.ai.anthropic_client.create_message", fake))
		stack.enter_context(mock.patch("savyant_hq.ai.anthropic_client.get_client", lambda settings: object()))
		stack.enter_context(mock.patch("savyant_hq.research.website_research.email_on_page", email_on_page))
		mail = stack.enter_context(mock.patch("frappe.sendmail", sendmail or mock.MagicMock()))
		yield mail


class FakeGemini:
	"""Stand-in for gemini_client._post: answers each agent with a submit_result function call."""

	def __init__(self, handlers):
		self.handlers = handlers
		self.calls = []

	def __call__(self, url, key, body, timeout=600):
		system = ((body.get("systemInstruction") or {}).get("parts") or [{}])[0].get("text", "")
		role = FakeClaude.role_of(system)
		contents = body["contents"]
		if len(contents) > 1:
			return {"candidates": [{"content": {"role": "model", "parts": [{"text": "Done."}]}, "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2}}
		user = contents[0]["parts"][0]["text"]
		self.calls.append({"role": role, "url": url, "tools": [d["name"] for t in body.get("tools") or [] for d in t.get("functionDeclarations", [])]})
		data = self.handlers[role](user)
		return {
			"candidates": [{"content": {"role": "model", "parts": [{"functionCall": {"name": "submit_result", "args": data}}]}, "finishReason": "STOP"}],
			"usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 200},
		}
