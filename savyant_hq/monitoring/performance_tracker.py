"""Per-agent daily performance (tasks, success rate, time, tokens, cost, quality) in HQ Agent Performance."""

import frappe
from frappe.utils import cint, flt, getdate, today


def _quality(role_key, day) -> tuple[float | None, str]:
	"""Share of the agent's outputs that passed the next quality gate."""
	q = lambda sql: frappe.db.sql(sql, (day,))[0]  # noqa: E731
	if role_key == "lead_hunter":
		total, ok = q("select count(*), sum(qualification_status='Qualified') from `tabHQ Prospect` where date(creation)=%s and qualification_status!='Pending'")
		return (flt(ok) / total * 100 if total else None), "discovered companies that passed qualification"
	if role_key == "lead_qualifier":
		total, ok = q("select count(*), sum(priority in ('HOT','WARM')) from `tabHQ Prospect` where date(modified)=%s and qualification_status='Qualified' and scored=1")
		return (flt(ok) / total * 100 if total else None), "qualified leads that scored HOT or WARM"
	if role_key == "vp_sales":
		total, ok = q("select count(*), sum(review_result='APPROVED') from `tabHQ Review` where date(creation)=%s")
		return (flt(ok) / total * 100 if total else None), "drafts approved by Agent 4"
	if role_key == "senior_reviewer":
		total, ok = q("select count(*), sum(approval_status in ('Approved','Sent')) from `tabHQ Human Approval` where date(modified)=%s and approval_status!='Pending'")
		return (flt(ok) / total * 100 if total else None), "Agent 4 approvals the human also approved"
	if role_key == "sales_director":
		runs, briefs = frappe.db.sql(
			"""select count(distinct t.run), count(distinct b.run) from `tabHQ Agent Task` t
			join `tabHQ Agent` a on a.name = t.agent and a.role_key = 'sales_director'
			left join `tabHQ Daily Brief` b on b.run = t.run
			where date(t.creation)=%s and t.run is not null""",
			(day,),
		)[0]
		return (flt(briefs) / runs * 100 if runs else None), "runs supervised by the Director that produced a morning brief"
	return None, ""


def update(day=None) -> list[dict]:
	day = getdate(day or today())
	rows = []
	for a in frappe.get_all("HQ Agent", filters={"agent_class": ["!=", "Retired"]}, fields=["name", "role_key"]):
		stats = frappe.db.sql(
			"""select count(*), sum(status='Completed'), sum(status='Failed'), avg(duration_sec),
			coalesce(sum(tokens_in + tokens_out), 0), coalesce(sum(est_cost), 0), sum(status='Blocked'), sum(status='Skipped')
			from `tabHQ Agent Task` where agent=%s and date(creation)=%s and status in ('Completed','Failed','Skipped','Blocked')""",
			(a.name, day),
		)[0]
		total = cint(stats[0])
		if not total:
			continue
		attempts = cint(stats[1]) + cint(stats[2])  # success rate counts real attempts only
		quality, note = _quality(a.role_key, day)
		name = frappe.db.get_value("HQ Agent Performance", {"agent": a.name, "reporting_date": day}, "name")
		doc = frappe.get_doc("HQ Agent Performance", name) if name else frappe.new_doc("HQ Agent Performance")
		doc.update(
			{
				"agent": a.name,
				"reporting_date": day,
				"total_tasks": total,
				"successful_tasks": cint(stats[1]),
				"failed_tasks": cint(stats[2]),
				"success_rate": round(cint(stats[1]) / attempts * 100, 1) if attempts else 0,
				"avg_execution_time": round(flt(stats[3]), 1),
				"token_consumption": cint(stats[4]),
				"api_cost": flt(stats[5], 4),
				"quality_score": round(quality, 1) if quality is not None else None,
				"performance_notes": "; ".join(
					filter(
						None,
						[
							f"Quality = {note}" if note else None,
							f"{cint(stats[6])} task(s) blocked by setup (API key, access or model), not counted as failures" if cint(stats[6]) else None,
							f"{cint(stats[7])} task(s) skipped by the daily budget" if cint(stats[7]) else None,
						],
					)
				)
				or None,
			}
		)
		doc.save(ignore_permissions=True)
		rows.append({"agent": a.name, "tasks": total, "ok": cint(stats[1]), "failed": cint(stats[2]), "success_rate": doc.success_rate, "avg_sec": doc.avg_execution_time, "tokens": doc.token_consumption, "cost": doc.api_cost, "quality": doc.quality_score})
	return rows
