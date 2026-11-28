"""v2: map v1 prospect statuses to the five-agent workflow and retire the v1 agents."""

import frappe

STATUS_MAP = {
	"New": ("Discovered", "Pending"),
	"Researched": ("Discovered", "Pending"),
	"Verified": ("Qualified", "Qualified"),
	"Rejected": ("Rejected", "Rejected"),
	"Unqualified": ("Nurture", "Qualified"),
}


def execute():
	for old, (status, qual) in STATUS_MAP.items():
		frappe.db.sql("update `tabHQ Prospect` set status=%s, qualification_status=%s where status=%s", (status, qual, old))
	frappe.db.sql("update `tabHQ Outreach Draft` set agent4_status='Approved' where status in ('Pending Approval','Approved','Sent') and ifnull(agent4_status,'') in ('','Pending Review')")
	from savyant_hq.install import ensure_roles, seed_agents

	ensure_roles()
	seed_agents()
