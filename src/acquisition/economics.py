"""Deterministic planning models; every output is an expectation, never actual spend."""
from __future__ import annotations

from math import isfinite


def number(value, name: str, *, minimum: float = 0, maximum: float = 1e12) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if not isfinite(result) or result < minimum or result > maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return result


def ratio(value, name: str) -> float:
    return number(value, name, maximum=1)


def divide(top: float, bottom: float) -> float | None:
    return top / bottom if bottom > 0 else None


def paid_scenario(config: dict) -> dict:
    budget = number(config.get("budget"), "budget")
    model = config.get("model")
    if model == "cpc":
        cpc = number(config.get("cpc"), "cpc")
        clicks = divide(budget, cpc)
        impressions = None
    elif model == "cpm":
        cpm = number(config.get("cpm"), "cpm")
        ctr = ratio(config.get("ctr"), "ctr")
        impressions = divide(budget * 1000, cpm)
        clicks = impressions * ctr if impressions is not None else None
        cpc = divide(budget, clicks or 0)
    else:
        raise ValueError("model must be cpc or cpm")
    lead_rate = ratio(config.get("lead_rate"), "lead_rate")
    qualification_rate = ratio(config.get("qualification_rate"), "qualification_rate")
    opportunity_rate = ratio(config.get("opportunity_rate"), "opportunity_rate")
    close_rate = ratio(config.get("close_rate"), "close_rate")
    revenue_per_customer = number(config.get("revenue_per_customer"), "revenue_per_customer")
    gross_margin = ratio(config.get("gross_margin"), "gross_margin")
    pipeline_per_opportunity = number(config.get("pipeline_per_opportunity", revenue_per_customer), "pipeline_per_opportunity")
    leads = clicks * lead_rate if clicks is not None else None
    qualified = leads * qualification_rate if leads is not None else None
    opportunities = qualified * opportunity_rate if qualified is not None else None
    customers = opportunities * close_rate if opportunities is not None else None
    revenue = customers * revenue_per_customer if customers is not None else None
    pipeline = opportunities * pipeline_per_opportunity if opportunities is not None else None
    gross_profit = revenue * gross_margin - budget if revenue is not None else None
    required_revenue = divide(budget, gross_margin)
    breakeven_roas = divide(1, gross_margin)
    value_per_click = lead_rate * qualification_rate * opportunity_rate * close_rate * revenue_per_customer * gross_margin
    return {"model": model, "budget": budget, "impressions": impressions, "clicks": clicks,
            "expected_leads": leads, "expected_qualified_leads": qualified, "expected_opportunities": opportunities,
            "expected_customers_fractional": customers, "expected_pipeline": pipeline, "expected_revenue": revenue,
            "cpl": divide(budget, leads or 0), "cpql": divide(budget, qualified or 0),
            "cost_per_opportunity": divide(budget, opportunities or 0), "ad_only_cac": divide(budget, customers or 0),
            "roas": divide(revenue or 0, budget), "break_even_cpc": value_per_click,
            "break_even_roas": breakeven_roas, "estimated_gross_profit_after_ads": gross_profit,
            "effective_cpc": cpc, "expected_outcomes_only": True,
            "limitations": "Fractional expected outcomes, ad spend only; excludes sales and production costs."}


def scenarios(config: dict) -> dict:
    base = paid_scenario(config)
    results = {"base": base}
    for label, multiplier in (("conservative", 0.75), ("optimistic", 1.25)):
        variant = dict(config)
        for key in ("lead_rate", "qualification_rate", "opportunity_rate", "close_rate"):
            variant[key] = min(1, number(config.get(key), key) * multiplier)
        results[label] = paid_scenario(variant)
    return results


def allocate(total_budget: float, plans: list[dict]) -> list[dict]:
    total_budget = number(total_budget, "total_budget")
    shares = [ratio(p.get("share"), "share") for p in plans]
    if abs(sum(shares) - 1) > 1e-6:
        raise ValueError("Allocation shares must sum to 1")
    return [{"channel": p.get("channel"), "share": share, "result": paid_scenario({**p, "budget": total_budget * share})}
            for p, share in zip(plans, shares)]
