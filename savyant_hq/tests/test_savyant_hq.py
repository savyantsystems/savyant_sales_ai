"""Savyant HQ tests. Claude and research are mocked (see fakes.py); nothing is sent and no budget is used.

Run: bench --site <site> run-tests --app savyant_hq
"""

import json
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from savyant_hq.agents.senior_reviewer import decide
from savyant_hq.ai.anthropic_client import echo_content
from savyant_hq.integrations import erpnext_crm
from savyant_hq.monitoring import agent_monitor
from savyant_hq.orchestration import agent_registry, orchestrator
from savyant_hq.research import website_research
from savyant_hq.sales import lead_scoring, outreach_generator
from savyant_hq.tests.fakes import FakeClaude, patched, task_input

ACME_SITE = "https://acme-test-fab.co.uk"
ACME_CAREERS = "https://jobs-board-test.example.org/acme-erp-manager"
ACME_REGISTRY = "https://find-and-update.company-information.service.gov.uk/company/99999999"
ACME_CONTACT_PAGE = "https://acme-test-fab.co.uk/team"


def src(url, verifies, claim, stype="Other"):
	return {"url": url, "source_type": stype, "verifies": verifies, "claim": claim}


def hunter(companies):
	def handler(user):
		return {"companies": companies, "shortfall_note": ""}

	return handler


ACME = {
	"company_name": "Acme Test Fabrication Ltd",
	"website": ACME_SITE,
	"country": "United Kingdom",
	"city": "Leeds",
	"region": "UK",
	"industry": "Metal fabrication",
	"industry_category": "Manufacturing",
	"employee_estimate": "40-60",
	"buying_signal": "Hiring an ERP Manager",
	"buying_signal_category": "ERP Hiring",
	"current_erp": "Sage 50",
	"migration_opportunity": "Possible",
	"source_url": ACME_CAREERS,
	"research_summary": "Acme is hiring an ERP Manager to lead a system replacement.",
	"reason": "ERP project starting",
	"sources": [src(ACME_CAREERS, "Buying Signal", "Job post for ERP Manager", "Job Posting"), src(ACME_SITE, "Website", "Official site", "Company Website")],
}
BIGCO = dict(ACME, company_name="BigCo Test Industries", website="https://bigco-test.example.com", sources=[src("https://bigco-test.example.com", "Website", "site")], source_url="https://bigco-test.example.com/jobs")


def qualifier(verdicts):
	"""verdicts: {company_name: dict-overrides}"""

	def handler(user):
		pid = task_input(user)["prospect"]
		name = frappe.db.get_value("HQ Prospect", pid, "company_name")
		base = {
			"qualification": "QUALIFIED",
			"reasons": "Registry and website confirm; job post confirms the ERP project.",
			"criteria": [{"criterion": "Genuine Company", "result": "PASS", "note": "registry"}],
			"company_status": "Active",
			"official_website": ACME_SITE,
			"employee_count_type": "Estimated",
			"employee_estimate": "40-60",
			"employee_evidence_url": ACME_REGISTRY,
			"industry_category": "Manufacturing",
			"erp_category": "ERP Replacement Opportunity",
			"current_erp": "Sage 50",
			"current_erp_evidence_url": ACME_CAREERS,
			"buying_signal_confirmed": True,
			"verification_sources": [
				src(ACME_REGISTRY, "Existence", "Active company, incorporated 2009", "Registry"),
				src(ACME_CAREERS, "Buying Signal", "ERP Manager vacancy", "Job Posting"),
			],
			"contacts": [{"name": "Jane Roe", "designation": "Operations Director", "relevance": "High", "source_url": ACME_CONTACT_PAGE, "email": "jane.roe@acme-test-fab.co.uk", "email_source_url": ACME_CONTACT_PAGE}],
			"intelligence": {"company_description": "Fabricator in Leeds"},
		}
		base.update(verdicts.get(name, {}))
		return base

	return handler


def vp_sales(score=22, outreach=True):
	def handler(user):
		inp = task_input(user)
		email = {
			"subject": "Your ERP Manager hire",
			"body": "Hi Jane, I saw Acme is hiring an ERP Manager...",
			"personalization_reason": "Job post",
			"referenced_signal": "ERP Manager vacancy",
			"cta": "Worth a short call?",
			"sources_used": [ACME_CAREERS, "https://unrelated-site.example.net/page"],
		}
		if inp.get("mode") == "revise_draft":
			return {"outreach": email | {"body": "Revised body"}, "changes_made": "Shortened"}
		comp = {"score": score, "explanation": "evidence"}
		out = {
			"scores": {k: comp for k in ("buying_intent", "icp_fit", "migration_opportunity", "size_growth", "decision_maker", "signal_strength", "evidence_quality")},
			"conversion": {"probability_percent": 35, "confidence": "Medium", "reasons": "Active project", "risks": "Incumbent partner", "missing_information": "Budget"},
			"report": {k: "x" for k in ("company_overview", "business_model", "current_erp", "erp_challenges", "buying_signals", "possible_requirements", "service_fit", "decision_maker_analysis", "outreach_approach", "next_action")},
			"recommended_action": "Approve and send the first email",
		}
		if outreach:
			out["outreach"] = email
		return out

	return handler


def reviewer(result="APPROVED", points=None, unsupported=None):
	pts = points or {"research_accuracy": 22, "personalization": 18, "business_relevance": 18, "professional_communication": 13, "value_proposition": 8, "cta_quality": 8}

	def handler(user):
		return {
			"scores": pts,
			"checklist": [{"item": "Company information correct", "passed": True}],
			"issues": [],
			"unsupported_claims": unsupported or [],
			"factual_errors": [],
			"compliance_risk": False,
			"spam_risk": "Low",
			"result": result,
			"feedback": "Good" if result == "APPROVED" else "Tighten the opening",
			"revision_instructions": "1. Shorter opening",
		}

	return handler


def director(user):
	inp = task_input(user)
	return {"headline": f"{inp['metrics']['overview']['qualified_today']} qualified today", "executive_summary": "ok", "recommended_actions": ["Approve drafts"], "quality_findings": [], "rework_requests": []}


class TestSavyantHQ(IntegrationTestCase):
	def setUp(self):
		s = frappe.get_single("HQ Settings")
		s.update({"dry_run": 1, "simulation_mode": 0, "ai_provider": "Anthropic Claude", "daily_budget_usd": 10, "region_uk": 1, "region_india": 0, "region_europe": 0, "region_uae": 0, "daily_lead_target": 500, "leads_per_run": 2, "brief_email_enabled": 0, "max_revisions": 2, "review_threshold": 75, "test_batch_limit": 0})
		s.anthropic_api_key = "sk-ant-test-key-not-real"
		s.save(ignore_permissions=True)
		frappe.clear_document_cache("HQ Settings", "HQ Settings")

	def tearDown(self):
		frappe.db.rollback()
		frappe.clear_document_cache("HQ Settings", "HQ Settings")

	def new_run(self):
		return frappe.get_doc({"doctype": "HQ Run", "trigger": "Test", "status": "Queued"}).insert(ignore_permissions=True).name

	def run_pipeline(self, handlers, emails=None):
		fake = FakeClaude(handlers)
		with patched(fake, emails_on_pages=emails or {ACME_CONTACT_PAGE: {"jane.roe@acme-test-fab.co.uk"}}) as mail:
			run = self.new_run()
			orchestrator.execute_run(run)
		return run, fake, mail

	# ------------------------------------------------------------ workflow

	def test_full_pipeline_with_mocked_claude(self):
		run, fake, mail = self.run_pipeline(
			{
				"AGENT-1": hunter([ACME, BIGCO]),
				"AGENT-2": qualifier({"BigCo Test Industries": {"employee_count_type": "Exact", "employee_count": 500, "official_website": "https://bigco-test.example.com"}}),
				"AGENT-3": vp_sales(),
				"AGENT-4": reviewer(),
				"AGENT-5": director,
			}
		)
		acme = frappe.get_doc("HQ Prospect", {"company_name": ACME["company_name"]})
		bigco = frappe.get_doc("HQ Prospect", {"company_name": BIGCO["company_name"]})
		self.assertEqual(acme.qualification_status, "Qualified")
		self.assertTrue(acme.verified)
		self.assertEqual(bigco.qualification_status, "Rejected", "500 employees must be rejected by the system")
		self.assertIn("above the 100 target", bigco.qualification_note)

		self.assertEqual(acme.fit_score, 22 + 20 + 15 + 10 + 10 + 10 + 10, "each component is capped at its weight")
		self.assertEqual(acme.priority, "HOT")
		self.assertEqual(acme.contact_email, "jane.roe@acme-test-fab.co.uk")

		draft = frappe.get_doc("HQ Outreach Draft", {"prospect": acme.name})
		self.assertEqual(draft.status, "Pending Approval")
		self.assertEqual(draft.agent4_status, "Approved")
		self.assertNotIn("unrelated-site", draft.sources_used, "sources outside the evidence are removed")
		self.assertTrue(frappe.db.exists("HQ Human Approval", {"outreach_draft": draft.name, "approval_status": "Pending"}))
		self.assertTrue(frappe.db.exists("HQ Review", {"outreach_draft": draft.name, "review_result": "APPROVED"}))
		self.assertTrue(frappe.db.exists("HQ Company Intelligence", {"prospect": acme.name}))
		self.assertTrue(frappe.db.exists("HQ Daily Brief", {"run": run}))
		mail.assert_not_called()

		r = frappe.get_doc("HQ Run", run)
		self.assertEqual(r.status, "Completed")
		self.assertEqual(r.total_discovered, 2)
		self.assertEqual(r.total_qualified, 1)
		self.assertGreater(r.est_cost, 0)
		self.assertEqual({c["role"] for c in fake.calls}, {"AGENT-1", "AGENT-2", "AGENT-3", "AGENT-4", "AGENT-5"})
		self.assertTrue(frappe.db.exists("HQ Agent Performance", {"agent": "Lead Hunter"}))

	def test_agents_use_their_own_prompts_tools_and_models(self):
		_, fake, _ = self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(), "AGENT-4": reviewer(), "AGENT-5": director})
		by_role = {c["role"]: c for c in fake.calls}
		self.assertNotIn("check_duplicate", by_role["AGENT-3"]["tools"])
		self.assertIn("check_duplicate", by_role["AGENT-1"]["tools"])
		self.assertIn("get_draft_for_review", by_role["AGENT-4"]["tools"])
		self.assertEqual(by_role["AGENT-3"]["model"], frappe.db.get_single_value("HQ Settings", "advanced_model"))

	def test_duplicate_company_is_not_created_twice(self):
		self.run_pipeline({"AGENT-1": hunter([ACME, ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(), "AGENT-4": reviewer(), "AGENT-5": director})
		self.assertEqual(frappe.db.count("HQ Prospect", {"company_name": ACME["company_name"]}), 1)

	# ------------------------------------------------------------ Agent 2 rules

	def test_single_domain_is_not_enough_to_qualify(self):
		one_domain = {ACME["company_name"]: {"verification_sources": [src(ACME_SITE, "Existence", "about page")], "official_website": ACME_SITE}}
		acme = dict(ACME, sources=[src(ACME_SITE, "Buying Signal", "news page")], source_url=ACME_SITE + "/news")
		self.run_pipeline({"AGENT-1": hunter([acme]), "AGENT-2": qualifier(one_domain), "AGENT-5": director})
		p = frappe.get_doc("HQ Prospect", {"company_name": ACME["company_name"]})
		self.assertEqual(p.qualification_status, "Needs More Information")
		self.assertFalse(p.verified)

	def test_unverifiable_company_is_rejected(self):
		self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({ACME["company_name"]: {"qualification": "REJECTED", "reasons": "No registry entry"}}), "AGENT-5": director})
		self.assertEqual(frappe.db.get_value("HQ Prospect", {"company_name": ACME["company_name"]}, "qualification_status"), "Rejected")

	def test_unknown_employee_size_needs_manual_review(self):
		self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({ACME["company_name"]: {"employee_count_type": "Unknown", "employee_estimate": ""}}), "AGENT-5": director})
		p = frappe.get_doc("HQ Prospect", {"company_name": ACME["company_name"]})
		self.assertEqual(p.qualification_status, "Needs More Information")
		self.assertTrue(p.needs_manual_review)

	def test_email_not_on_source_page_is_never_saved(self):
		self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(), "AGENT-4": reviewer(), "AGENT-5": director}, emails={ACME_CONTACT_PAGE: set()})
		p = frappe.get_doc("HQ Prospect", {"company_name": ACME["company_name"]})
		contact = frappe.get_doc("HQ Contact", {"prospect": p.name})
		self.assertFalse(contact.business_email)
		self.assertEqual(contact.email_verification_status, "Rejected - Not on Source Page")
		self.assertFalse(p.outreach_ready)

	# ------------------------------------------------------------ Agent 3 / 4

	def test_score_is_capped_and_banded(self):
		s = frappe.get_single("HQ Settings")
		comps, total = lead_scoring.compute({"buying_intent": {"score": 99}, "icp_fit": {"score": -5}, "evidence_quality": {"score": 7}}, s)
		self.assertEqual(comps["buying_intent_score"], 25)
		self.assertEqual(comps["icp_fit_score"], 0)
		self.assertEqual(total, 32)
		self.assertEqual(lead_scoring.priority(85, s), "HOT")
		self.assertEqual(lead_scoring.priority(65, s), "WARM")
		self.assertEqual(lead_scoring.priority(45, s), "LOW PRIORITY")
		self.assertEqual(lead_scoring.priority(10, s), "REJECT / NURTURE")

	def test_low_score_gets_no_email(self):
		self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(score=3), "AGENT-5": director})
		p = frappe.get_doc("HQ Prospect", {"company_name": ACME["company_name"]})
		self.assertEqual(p.status, "Nurture")
		self.assertFalse(frappe.db.exists("HQ Outreach Draft", {"prospect": p.name}))

	def test_reviewer_is_stricter_never_looser(self):
		low = {"research_accuracy": 15, "personalization": 10, "business_relevance": 10, "professional_communication": 10, "value_proposition": 5, "cta_quality": 5}
		verdict, total, _, _ = decide(reviewer("APPROVED", low)(""), 75)
		self.assertEqual((verdict, total), ("REVISION REQUIRED", 55))
		verdict, *_ = decide(reviewer("APPROVED", unsupported=["Claims a 30% saving"])(""), 75)
		self.assertEqual(verdict, "REVISION REQUIRED", "unsupported claims block approval")
		verdict, *_ = decide(reviewer("REJECTED")(""), 75)
		self.assertEqual(verdict, "REJECTED")

	def test_revision_loop_ends_in_manual_review(self):
		frappe.db.set_single_value("HQ Settings", "max_revisions", 1)
		_, fake, _ = self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(), "AGENT-4": reviewer("REVISION REQUIRED"), "AGENT-5": director})
		d = frappe.get_doc("HQ Outreach Draft", {"prospect": frappe.db.get_value("HQ Prospect", {"company_name": ACME["company_name"]})})
		self.assertEqual(d.revision_count, 1)
		self.assertEqual(d.body, "Revised body")
		self.assertEqual(d.status, "Pending Approval")
		self.assertEqual(d.agent4_status, "Manual Review")
		self.assertEqual(sum(1 for c in fake.calls if c["role"] == "AGENT-4"), 2)

	# ------------------------------------------------------------ Agent 5 / budget

	def test_budget_stops_new_ai_tasks(self):
		frappe.get_doc({"doctype": "HQ Agent Task", "agent": "Lead Hunter", "task_type": "Discovery", "status": "Completed", "est_cost": 11}).insert(ignore_permissions=True)
		run, fake, _ = self.run_pipeline({})
		self.assertEqual(fake.calls, [], "no Claude call once the budget is used")
		r = frappe.get_doc("HQ Run", run)
		self.assertEqual(r.status, "Budget Stopped")
		self.assertTrue(frappe.db.exists("HQ Agent Log", {"run": run, "step_type": "Budget"}))
		self.assertTrue(frappe.db.exists("HQ Daily Brief", {"run": run}), "the brief is still produced, without AI")

	def test_director_sees_repeated_failures(self):
		for _ in range(2):
			frappe.get_doc({"doctype": "HQ Agent Task", "agent": "Lead Qualifier", "task_type": "Qualification", "status": "Failed", "error": "boom"}).insert(ignore_permissions=True)
		signals = agent_monitor.quality_signals()
		self.assertIn("Lead Qualifier", [f["agent"] for f in signals["repeated_failures"]])

	def test_director_rework_request_requeues_prospect(self):
		self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(), "AGENT-4": reviewer(), "AGENT-5": director})
		pid = frappe.db.get_value("HQ Prospect", {"company_name": ACME["company_name"]})
		director_agent = agent_registry.get("sales_director")
		director_agent.queue_rework([{"agent_code": "AGENT-2", "reference": pid, "reason": "Signal looks weak"}])
		self.assertTrue(frappe.db.exists("HQ Agent Task", {"task_type": "Rework", "status": "Queued", "prospect": pid}))

	# ------------------------------------------------------------ security & safety

	def _user(self, role):
		email = f"hq-{role.lower().replace(' ', '-')}@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc({"doctype": "User", "email": email, "first_name": role, "send_welcome_email": 0, "roles": [{"role": role}]}).insert(ignore_permissions=True)
		return email

	def _pending_draft(self):
		self.run_pipeline({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(), "AGENT-4": reviewer(), "AGENT-5": director})
		return frappe.get_doc("HQ Outreach Draft", {"prospect": frappe.db.get_value("HQ Prospect", {"company_name": ACME["company_name"]})})

	def test_only_approvers_can_approve(self):
		draft = self._pending_draft()
		for role in ("HQ Sales User", "HQ Viewer"):
			frappe.set_user(self._user(role))
			try:
				self.assertRaises(frappe.PermissionError, frappe.get_doc("HQ Outreach Draft", draft.name).approve)
			finally:
				frappe.set_user("Administrator")
		frappe.set_user(self._user("HQ Approver"))
		try:
			self.assertEqual(frappe.get_doc("HQ Outreach Draft", draft.name).approve(), "Approved")
		finally:
			frappe.set_user("Administrator")

	def test_non_admin_cannot_change_settings_or_run(self):
		frappe.set_user(self._user("HQ Approver"))
		try:
			s = frappe.get_doc("HQ Settings")
			s.dry_run = 0
			self.assertRaises(frappe.PermissionError, s.save)
			from savyant_hq import api

			self.assertRaises(frappe.PermissionError, api.run_now)
		finally:
			frappe.set_user("Administrator")

	def test_api_key_never_exposed(self):
		from savyant_hq import api

		self._pending_draft()
		payload = json.dumps([api.get_office_data(), api.get_overview("all"), api.get_map_data()], default=str)
		self.assertNotIn("sk-ant-test-key-not-real", payload)
		logs = " ".join(frappe.get_all("HQ Agent Log", pluck="content"))
		self.assertNotIn("sk-ant-test-key-not-real", logs)

	def test_approval_never_sends_and_dry_run_blocks_sending(self):
		draft = self._pending_draft()
		with mock.patch("frappe.sendmail") as mail:
			draft.approve()
			mail.assert_not_called()
			self.assertRaises(frappe.ValidationError, frappe.get_doc("HQ Outreach Draft", draft.name).send_email)
			mail.assert_not_called()
		self.assertEqual(frappe.db.get_value("HQ Outreach Draft", draft.name, "status"), "Approved")

	def test_sending_requires_human_approval(self):
		draft = self._pending_draft()
		frappe.db.set_single_value("HQ Settings", "dry_run", 0)
		with mock.patch("frappe.sendmail") as mail:
			self.assertRaises(frappe.ValidationError, frappe.get_doc("HQ Outreach Draft", draft.name).send_email)
			mail.assert_not_called()
			d = frappe.get_doc("HQ Outreach Draft", draft.name)
			d.approve()
			d.send_email()
			mail.assert_called_once()
		self.assertEqual(frappe.db.get_value("HQ Outreach Draft", draft.name, "status"), "Sent")

	def test_do_not_contact_blocks_outreach(self):
		draft = self._pending_draft()
		p = frappe.get_doc("HQ Prospect", draft.prospect)
		p.do_not_contact = 1
		p.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("HQ Outreach Draft", draft.name, "status"), "Rejected")
		self.assertRaises(outreach_generator.DraftRefused, outreach_generator.create_draft, p, {"subject": "x", "body": "y"})

	def test_status_cannot_be_changed_by_editing(self):
		draft = self._pending_draft()
		d = frappe.get_doc("HQ Outreach Draft", draft.name)
		d.status = "Approved"
		self.assertRaises(frappe.ValidationError, d.save)

	def test_duplicate_prospect_creates_one_crm_lead(self):
		if not erpnext_crm.available():
			self.skipTest("ERPNext not installed")
		draft = self._pending_draft()
		p = frappe.get_doc("HQ Prospect", draft.prospect)
		first = erpnext_crm.sync_prospect(p)
		p.reload()
		second = erpnext_crm.sync_prospect(p)
		self.assertEqual(first, second)
		self.assertEqual(frappe.db.count("Lead", {"hq_prospect": p.name}), 1)

	def test_linkedin_is_never_fetched(self):
		self.assertRaises(website_research.FetchBlocked, website_research.fetch_url, "https://www.linkedin.com/company/acme")

	def test_fallback_echo_rules(self):
		content = [
			{"type": "thinking", "thinking": "", "signature": "x"},
			{"type": "tool_use", "id": "a", "name": "fetch_url", "input": {}},
			{"type": "text", "text": "partial"},
			{"type": "fallback", "from": {"model": "m1"}, "to": {"model": "m2"}},
			{"type": "thinking", "thinking": "", "signature": "y"},
			{"type": "text", "text": "final"},
		]
		self.assertEqual([b["type"] for b in echo_content(content)], ["text", "fallback", "thinking", "text"])


class TestSetupProblems(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_missing_key_is_blocked_not_failed(self):
		from savyant_hq.ai.anthropic_client import ConfigError
		from savyant_hq.monitoring import performance_tracker

		s = frappe.get_single("HQ Settings")
		s.simulation_mode = 0
		s.ai_provider = "Anthropic Claude"
		s.daily_budget_usd = 10
		s.save(ignore_permissions=True)

		def no_key(client, params, use_fallback):
			raise ConfigError("Anthropic API key is not set in HQ Settings")

		before = {r["agent"]: r for r in performance_tracker.update()}.get("Lead Hunter", {}).get("failed", 0)
		with mock.patch("savyant_hq.ai.anthropic_client.create_message", no_key), mock.patch("savyant_hq.ai.anthropic_client.get_client", lambda settings: object()):
			agent = agent_registry.get("lead_hunter")
			task, result = agent.execute({"region": "UK", "max_companies": 1}, instructions="test")
		self.assertIsNone(result)
		self.assertEqual(frappe.db.get_value("HQ Agent Task", task.name, "status"), "Blocked")
		rows = {r["agent"]: r for r in performance_tracker.update()}
		self.assertEqual(rows["Lead Hunter"]["failed"], before, "setup problems are not counted as agent failures")


class TestGeminiProvider(IntegrationTestCase):
	def setUp(self):
		s = frappe.get_single("HQ Settings")
		s.update({"ai_provider": "Google Gemini", "gemini_model": "gemini-2.5-flash", "gemini_advanced_model": "gemini-2.5-flash", "gemini_fast_model": "gemini-2.5-flash-lite",
			"simulation_mode": 0, "dry_run": 1, "daily_budget_usd": 10, "region_uk": 1, "region_india": 0, "region_europe": 0, "region_uae": 0,
			"daily_lead_target": 500, "leads_per_run": 2, "brief_email_enabled": 0, "test_batch_limit": 0})
		s.gemini_api_key = "gemini-test-key-not-real"
		s.save(ignore_permissions=True)

	def tearDown(self):
		frappe.db.rollback()

	def test_pipeline_runs_on_gemini(self):
		from savyant_hq.ai import gemini_client
		from savyant_hq.tests.fakes import FakeGemini

		fake = FakeGemini({"AGENT-1": hunter([ACME]), "AGENT-2": qualifier({}), "AGENT-3": vp_sales(), "AGENT-4": reviewer(), "AGENT-5": director})
		with mock.patch.object(gemini_client, "_post", fake), mock.patch("savyant_hq.research.website_research.email_on_page", lambda e, u: (True, "mock")):
			run = frappe.get_doc({"doctype": "HQ Run", "trigger": "Test", "status": "Queued"}).insert(ignore_permissions=True).name
			orchestrator.execute_run(run)
		p = frappe.get_doc("HQ Prospect", {"company_name": ACME["company_name"]})
		self.assertEqual(p.qualification_status, "Qualified")
		self.assertTrue(frappe.db.exists("HQ Outreach Draft", {"prospect": p.name, "status": "Pending Approval"}))
		self.assertIn("gemini-2.5-flash:generateContent", fake.calls[0]["url"])
		self.assertIn("search_web", fake.calls[0]["tools"], "Gemini gets web search through the search_web tool")
		task = frappe.get_all("HQ Agent Task", filters={"run": run, "task_type": "Discovery"}, fields=["model", "est_cost", "status"])[0]
		self.assertEqual((task.model, task.status), ("gemini-2.5-flash", "Completed"))
		self.assertGreater(task.est_cost, 0)

	def test_schema_conversion(self):
		from savyant_hq.agents import prompts
		from savyant_hq.ai.gemini_client import to_gemini_schema

		out = to_gemini_schema(prompts.LEAD_QUALIFIER_OUTPUT)
		self.assertEqual(out["type"], "OBJECT")
		self.assertEqual(out["properties"]["contacts"]["items"]["type"], "OBJECT")
		self.assertNotIn("minItems", json.dumps(to_gemini_schema(prompts.LEAD_HUNTER_OUTPUT)))

	def test_bad_key_is_blocked(self):
		from savyant_hq.ai import gemini_client
		from savyant_hq.ai.anthropic_client import ConfigError

		def denied(url, key, body, timeout=600):
			raise ConfigError("Gemini API 403: API key not valid")

		with mock.patch.object(gemini_client, "_post", denied):
			task, result = agent_registry.get("lead_hunter").execute({"region": "UK", "max_companies": 1}, instructions="test")
		self.assertEqual(frappe.db.get_value("HQ Agent Task", task.name, "status"), "Blocked")
