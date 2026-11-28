"""Token usage accumulated across the turns of one agent task."""

from dataclasses import asdict, dataclass

from frappe.utils import cint


@dataclass
class Usage:
	input_tokens: int = 0
	output_tokens: int = 0
	cache_read_tokens: int = 0
	cache_write_tokens: int = 0
	web_searches: int = 0
	turns: int = 0

	def add(self, u: dict | None):
		u = u or {}
		self.input_tokens += cint(u.get("input_tokens"))
		self.cache_write_tokens += cint(u.get("cache_creation_input_tokens"))
		self.cache_read_tokens += cint(u.get("cache_read_input_tokens"))
		self.output_tokens += cint(u.get("output_tokens"))
		self.web_searches += cint((u.get("server_tool_use") or {}).get("web_search_requests"))
		self.turns += 1

	@property
	def total_input(self) -> int:
		return self.input_tokens + self.cache_write_tokens + self.cache_read_tokens

	def as_dict(self):
		return asdict(self)
