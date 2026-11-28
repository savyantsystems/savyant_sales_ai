# Copyright (c) 2026, Savyant Systems and contributors
# For license information, please see license.txt

import json
import re

import frappe
import jsonschema
from frappe import _
from frappe.model.document import Document


class HQAgent(Document):
	def validate(self):
		for field in ("input_schema", "output_schema"):
			raw = (self.get(field) or "").strip()
			if not raw:
				continue
			try:
				schema = json.loads(raw)
				jsonschema.Draft202012Validator.check_schema(schema)
			except (ValueError, jsonschema.SchemaError) as e:
				frappe.throw(_("{0} is not a valid JSON Schema: {1}").format(self.meta.get_label(field), str(e)[:300]))
			if field == "output_schema" and schema.get("type") != "object":
				frappe.throw(_("Output Schema must describe a JSON object"))
		if self.agent_type != "LLM" or self.agent_class == "Retired":
			return
		from savyant_hq.agents.tools import tool_names

		unknown = [t for t in self.tool_list() if t not in tool_names()]
		if unknown:
			frappe.throw(_("Unknown tools: {0}").format(", ".join(unknown)))
		if not (self.system_prompt or "").strip():
			frappe.throw(_("System Prompt is required for LLM agents"))
		if "submit_result" in self.tool_list() and not (self.output_schema or "").strip():
			frappe.throw(_("Agents that use submit_result need an Output Schema"))

	def tool_list(self):
		return [t for t in re.split(r"[\s,]+", self.tools or "") if t]
