"""Demo workload model; capacity value is not cash savings."""
from __future__ import annotations

from src.acquisition.economics import number, ratio


def calculate(data: dict) -> dict:
    visitors = number(data.get("monthly_visitors"), "monthly_visitors")
    demos = number(data.get("monthly_live_demos"), "monthly_live_demos")
    minutes = number(data.get("average_demo_minutes"), "average_demo_minutes")
    hourly = number(data.get("hourly_team_cost"), "hourly_team_cost")
    replaceable = ratio(data.get("replaceable_share"), "replaceable_share")
    monthly_hours = demos * minutes / 60 * replaceable
    annual_hours = monthly_hours * 12
    capacity_value = annual_hours * hourly
    scenario = None
    if data.get("conversion_scenario"):
        c = data["conversion_scenario"]
        uplift = ratio(c.get("incremental_conversion_rate"), "incremental_conversion_rate")
        value = number(c.get("revenue_per_conversion"), "revenue_per_conversion")
        scenario = {"incremental_conversions_expected_annual": visitors * 12 * uplift,
                    "incremental_revenue_expected_annual": visitors * 12 * uplift * value,
                    "assumptions": {"incremental_conversion_rate": uplift, "revenue_per_conversion": value}}
    return {"potential_hours_recovered_monthly": monthly_hours, "potential_hours_recovered_annual": annual_hours,
            "annual_capacity_value": capacity_value, "optional_conversion_scenario": scenario,
            "formulas": ["monthly hours = live demos × minutes ÷ 60 × replaceable share",
                         "annual capacity value = monthly hours × 12 × hourly team cost",
                         "optional modeled revenue = monthly visitors × 12 × incremental conversion rate × revenue per conversion"],
            "limitations": "Capacity value is redeployable time, not cash savings. Optional conversion revenue is separate and must not be added to capacity value. No actual outcome is implied."}
