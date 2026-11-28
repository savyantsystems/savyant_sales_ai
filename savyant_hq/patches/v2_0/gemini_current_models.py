"""gemini-2.5-* is no longer offered to new Gemini API users; move unchanged defaults to current models."""

import frappe

OLD = {"gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"}
NEW = {"gemini_advanced_model": "gemini-3.8-flash", "gemini_model": "gemini-3.8-flash", "gemini_fast_model": "gemini-flash-lite-latest"}


def execute():
	for field, value in NEW.items():
		if frappe.db.get_single_value("HQ Settings", field) in OLD or not frappe.db.get_single_value("HQ Settings", field):
			frappe.db.set_single_value("HQ Settings", field, value)
