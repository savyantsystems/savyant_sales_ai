"""Agent 1 - Lead Hunter: discovers companies with evidenced ERP buying signals, region by region."""

import frappe
from frappe.utils import getdate, now_datetime

from savyant_hq.agents.base import BaseAgent
from savyant_hq.research import evidence_manager
from savyant_hq.sales import duplicate_detection, qualification
from savyant_hq.utils import commit

REGION_HINTS = {
	"UK": "Use web search and job portals for signals, and uk_company_search (SIC codes {sic}) / uk_company_profile to confirm the company and its size.",
	"India": "Use web search (job portals, industry associations, trade-fair exhibitor lists, expansion news) and global_company_search with jurisdiction_code 'in'.",
	"Europe": "Focus on Germany, Netherlands, Belgium, Ireland, France and the Nordics. Use web search and global_company_search with the lowercase ISO country code.",
	"UAE": "Focus on Dubai, including free zones (JAFZA, DMCC, DAFZA) and mainland trading / manufacturing firms. Use web search (chamber and free-zone directories, job portals, news).",
}


class LeadHunter(BaseAgent):
	role_key = "lead_hunter"
	task_type = "Discovery"

	def discover(self, region: str, max_companies: int) -> dict:
		known = frappe.get_all("HQ Prospect", filters={"region": region}, pluck="company_name", order_by="creation desc", limit=200)
		hint = REGION_HINTS.get(region, "").replace("{sic}", self.settings.uk_sic_codes or "-")
		task, result = self.execute(
			{"region": region, "max_companies": max_companies, "already_known": known, "hints": hint},
			instructions=f"Discover up to {max_companies} new companies in {region} with genuine, evidenced ERP buying signals.",
		)
		stats = {"task": task.name, "discovered": 0, "duplicates": 0, "invalid": 0, "shortfall": None}
		if not result:
			return stats
		stats["shortfall"] = result.get("shortfall_note")
		for c in (result.get("companies") or [])[:max_companies]:
			try:
				name = self.save_company(c, region)
			except Exception as e:
				stats["invalid"] += 1
				self.milestone(f"Lead Hunter result for {c.get('company_name')} was not saved: {str(e)[:200]}", task.name)
				continue
			if name is None:
				stats["duplicates"] += 1
				self.milestone(f"Lead Hunter skipped duplicate {c.get('company_name')}", task.name)
			else:
				stats["discovered"] += 1
				self.milestone(f"Lead Hunter discovered {c.get('company_name')} ({region}): {c.get('buying_signal')}", task.name)
		commit()
		return stats

	def save_company(self, c: dict, region: str) -> str | None:
		if duplicate_detection.find_duplicate(c["company_name"], c.get("country"), c.get("website")):
			return None
		sources = list(c.get("sources") or [])
		if c.get("source_url") and c["source_url"] not in [s.get("url") for s in sources]:
			sources.append({"url": c["source_url"], "source_type": "Other", "verifies": "Buying Signal", "claim": c.get("buying_signal") or "", "published_on": c.get("source_published_on")})
		if not any((s.get("url") or "").startswith("http") for s in sources):
			raise ValueError("no source URL")
		published = None
		if c.get("source_published_on"):
			try:
				published = getdate(c["source_published_on"])
			except Exception:
				published = None
		emp = (c.get("employee_estimate") or "").strip()
		p = frappe.get_doc(
			{
				"doctype": "HQ Prospect",
				"company_name": c["company_name"].strip()[:140],
				"website": (c.get("website") or "")[:500],
				"region": c.get("region") if c.get("region") in ("India", "UK", "Europe", "UAE") else region,
				"country": (c.get("country") or "")[:140],
				"city": (c.get("city") or "")[:140],
				"industry": (c.get("industry") or "")[:140],
				"industry_category": c.get("industry_category") or "",
				"employee_estimate": emp if emp.lower() != "unknown" else "",
				"employee_count_type": "Estimated" if emp and emp.lower() != "unknown" else "Unknown",
				"employee_evidence": (c.get("employee_source_url") or "")[:500],
				"buying_signal": (c.get("buying_signal") or "")[:140],
				"buying_signal_category": c.get("buying_signal_category") or "",
				"current_erp": "" if (c.get("current_erp") or "").lower() in ("", "unknown") else c["current_erp"][:140],
				"migration_opportunity": c.get("migration_opportunity") or "Unknown",
				"discovery_source": (c.get("source_url") or "")[:500],
				"source_published_on": published,
				"signal_summary": (c.get("research_summary") or "")[:2000],
				"research_summary": c.get("research_summary"),
				"reason_potential": (c.get("reason") or "")[:2000],
				"status": "Discovered",
				"qualification_status": "Pending",
				"first_discovered": now_datetime(),
				"source_agent": self.agent.name,
				"found_in_run": self.run,
			}
		)
		evidence_manager.add_sources(p, sources, self.agent.name)
		p.insert(ignore_permissions=True)
		qualification.save_intelligence(p.name, {"research_findings": c.get("research_summary"), "buying_intent": c.get("reason")})
		return p.name
