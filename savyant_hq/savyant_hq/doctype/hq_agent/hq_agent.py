# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document


class HQAgent(Document):
	def validate(self):
		if self.agent_type != "LLM":
			return
		from savyant_hq.engine.tools import SERVER_TOOLS, TOOLS

		unknown = [t for t in self.tool_list() if t not in TOOLS and t not in SERVER_TOOLS]
		if unknown:
			frappe.throw(_("Unknown tools: {0}").format(", ".join(unknown)))
		if not (self.system_prompt or "").strip():
			frappe.throw(_("System Prompt is required for LLM agents"))

	def tool_list(self):
		return [t for t in re.split(r"[\s,]+", self.tools or "") if t]
