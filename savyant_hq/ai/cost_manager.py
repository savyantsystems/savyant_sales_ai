"""Model pricing, cost estimates and the central daily budget gate."""

import frappe
from frappe.utils import flt, today

from savyant_hq.utils import commit, log_event


class BudgetExceeded(Exception):
	pass


# Cache writes (5-minute TTL) cost 1.25x input; reads default to 0.1x input unless the price table says otherwise.
CACHE_WRITE_FACTOR = 1.25
CACHE_READ_FACTOR = 0.1


def price_for(settings, model: str) -> dict:
	for row in settings.get("model_prices") or []:
		if (row.model or "").strip() == (model or "").strip():
			inp = flt(row.input_per_mtok)
			return {
				"input": inp,
				"output": flt(row.output_per_mtok),
				"cache_read": flt(row.cache_read_per_mtok) or inp * CACHE_READ_FACTOR,
			}
	inp = flt(settings.price_input_per_mtok) or 4
	return {"input": inp, "output": flt(settings.price_output_per_mtok) or 20, "cache_read": inp * CACHE_READ_FACTOR}


def estimate_cost(settings, model, usage) -> float:
	p = price_for(settings, model)
	return round(
		usage.input_tokens / 1e6 * p["input"]
		+ usage.cache_write_tokens / 1e6 * p["input"] * CACHE_WRITE_FACTOR
		+ usage.cache_read_tokens / 1e6 * p["cache_read"]
		+ usage.output_tokens / 1e6 * p["output"]
		+ usage.web_searches / 1000 * flt(settings.price_web_search_per_1k or 10),
		6,
	)


def spent_today() -> float:
	return flt(frappe.db.sql("select coalesce(sum(est_cost), 0) from `tabHQ Agent Task` where creation >= %s", (today(),))[0][0], 6)


def budget(settings) -> float:
	return flt(settings.daily_budget_usd)


def remaining(settings) -> float | None:
	b = budget(settings)
	return None if not b else round(b - spent_today(), 6)


def check_budget(settings, run=None, agent=None):
	"""Called before every AI task (and every retry). Raises BudgetExceeded once the day's budget is used.

	Tasks already running are allowed to finish; only new tasks are refused.
	"""
	b = budget(settings)
	if not b:
		return
	spent = spent_today()
	if spent >= b:
		record_budget_event(run, agent, f"Daily AI budget ${b:.2f} reached (spent ${spent:.4f}); no new AI tasks will start today")
		raise BudgetExceeded(f"Daily AI budget of ${b:.2f} reached")


def hard_limit_reached(settings, running_cost: float) -> bool:
	"""Safety net inside a running task: stop only if the day goes 25% over budget."""
	b = budget(settings)
	return bool(b) and spent_today() + running_cost >= b * 1.25


def record_budget_event(run, agent, message):
	if run and frappe.db.exists("HQ Run", run):
		if frappe.db.get_value("HQ Run", run, "budget_stopped"):
			return
		frappe.db.set_value("HQ Run", run, "budget_stopped", 1)
		commit()
	log_event(run, agent=agent, step_type="Budget", content=message)
