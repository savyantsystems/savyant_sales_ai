"""Exact pipeline numbers for the dashboard, reports and the morning brief (all computed in SQL)."""

import frappe
from frappe.utils import add_days, cint, flt, get_first_day, today

REGIONS = ["UK", "Europe", "UAE", "India"]
ERP_BUCKETS = ["SAP", "Microsoft Dynamics", "Oracle", "Odoo", "Tally", "Excel / Manual", "ERPNext", "Unknown"]
INDUSTRIES = ["Manufacturing", "Trading", "FMCG", "Wholesale", "Logistics", "Warehousing", "Services", "Other"]


def erp_bucket(current_erp: str | None, erp_category: str | None = None) -> str:
	s = (current_erp or "").lower()
	if "sap" in s:
		return "SAP"
	if "dynamics" in s or "navision" in s or "microsoft" in s:
		return "Microsoft Dynamics"
	if "oracle" in s or "netsuite" in s:
		return "Oracle"
	if "odoo" in s:
		return "Odoo"
	if "tally" in s or erp_category == "Accounting / Tally-Based Operations":
		return "Tally"
	if "excel" in s or "sheet" in s or erp_category == "Excel / Manual Operations":
		return "Excel / Manual"
	if "erpnext" in s or "frappe" in s or erp_category == "ERPNext-Specific Requirement":
		return "ERPNext"
	return "Unknown"


def industry_bucket(cat: str | None) -> str:
	return cat if cat in INDUSTRIES else "Other"


def _since(period):
	return {"today": today(), "7d": add_days(today(), -6), "30d": add_days(today(), -29), "month": get_first_day(today()), "all": "2000-01-01"}.get(period, today())


def funnel(period="today") -> dict:
	since = _since(period)
	one = lambda sql, *a: cint(frappe.db.sql(sql, a)[0][0])  # noqa: E731
	return {
		"Discovered": one("select count(*) from `tabHQ Prospect` where creation >= %s", since),
		"Verified": one("select count(*) from `tabHQ Prospect` where verified=1 and creation >= %s", since),
		"Qualified": one("select count(*) from `tabHQ Prospect` where qualification_status='Qualified' and creation >= %s", since),
		"Scored": one("select count(*) from `tabHQ Prospect` where scored=1 and creation >= %s", since),
		"Draft Generated": one("select count(*) from `tabHQ Outreach Draft` where draft_type='First Touch' and creation >= %s", since),
		"Reviewed": one("select count(distinct outreach_draft) from `tabHQ Review` where creation >= %s", since),
		"Human Approved": one("select count(*) from `tabHQ Outreach Draft` where approved_on is not null and creation >= %s", since),
		"Manually Sent": one("select count(*) from `tabHQ Outreach Draft` where status='Sent' and creation >= %s", since),
	}


def distribution(period="all") -> dict:
	since = _since(period)
	rows = frappe.db.sql(
		"""select region, industry_category, current_erp, erp_category, qualification_status, priority
		from `tabHQ Prospect` where creation >= %s""",
		(since,),
		as_dict=True,
	)
	region = {r: {"discovered": 0, "qualified": 0, "rejected": 0, "hot": 0} for r in REGIONS}
	erp = {b: {"discovered": 0, "qualified": 0} for b in ERP_BUCKETS}
	industry = {i: {"discovered": 0, "qualified": 0} for i in INDUSTRIES}
	for r in rows:
		q = r.qualification_status == "Qualified"
		if r.region in region:
			region[r.region]["discovered"] += 1
			region[r.region]["qualified"] += q
			region[r.region]["rejected"] += r.qualification_status == "Rejected"
			region[r.region]["hot"] += r.priority == "HOT"
		b = erp_bucket(r.current_erp, r.erp_category)
		erp[b]["discovered"] += 1
		erp[b]["qualified"] += q
		i = industry_bucket(r.industry_category)
		industry[i]["discovered"] += 1
		industry[i]["qualified"] += q
	return {"region": region, "erp": erp, "industry": industry}


def overview(period="today") -> dict:
	since = _since(period)
	settings = frappe.get_cached_doc("HQ Settings")
	f = funnel(period)
	cnt = lambda dt, flt_: frappe.db.count(dt, flt_)  # noqa: E731
	spent = flt(frappe.db.sql("select coalesce(sum(est_cost),0) from `tabHQ Agent Task` where creation >= %s", (since,))[0][0], 4)
	spent_today = flt(frappe.db.sql("select coalesce(sum(est_cost),0) from `tabHQ Agent Task` where creation >= %s", (today(),))[0][0], 4)
	spent_month = flt(frappe.db.sql("select coalesce(sum(est_cost),0) from `tabHQ Agent Task` where creation >= %s", (get_first_day(today()),))[0][0], 4)
	qualified_today = cnt("HQ Prospect", {"qualification_status": "Qualified", "modified": [">=", today()]})
	return {
		"period": period,
		"daily_target": cint(settings.daily_lead_target) or 10,
		"qualified_today": qualified_today,
		"funnel": f,
		"rejected": cnt("HQ Prospect", {"qualification_status": "Rejected", "creation": [">=", since]}),
		"needs_info": cnt("HQ Prospect", {"qualification_status": "Needs More Information", "creation": [">=", since]}),
		"hot": cnt("HQ Prospect", {"priority": "HOT", "creation": [">=", since]}),
		"warm": cnt("HQ Prospect", {"priority": "WARM", "creation": [">=", since]}),
		"low": cnt("HQ Prospect", {"priority": "LOW PRIORITY", "creation": [">=", since]}),
		"pending_approval": cnt("HQ Outreach Draft", {"status": "Pending Approval"}),
		"manual_review": cnt("HQ Outreach Draft", {"status": "Pending Approval", "agent4_status": "Manual Review"}),
		"approved_drafts": cnt("HQ Outreach Draft", {"status": "Approved"}),
		"rejected_drafts": cnt("HQ Outreach Draft", {"status": "Rejected", "creation": [">=", since]}),
		"revision_requests": cnt("HQ Review", {"review_result": "REVISION REQUIRED", "creation": [">=", since]}),
		"in_review": cnt("HQ Outreach Draft", {"status": "Draft"}),
		"spent": spent,
		"spent_today": spent_today,
		"spent_month": spent_month,
		"budget": flt(settings.daily_budget_usd),
		"cost_per_qualified_lead": round(spent / f["Qualified"], 4) if f["Qualified"] else None,
		"tokens": cint(frappe.db.sql("select coalesce(sum(tokens_in+tokens_out),0) from `tabHQ Agent Task` where creation >= %s", (since,))[0][0]),
		"dry_run": bool(cint(settings.dry_run)),
		"simulation": bool(cint(settings.get("simulation_mode"))),
	}
