"""Local A/B reporting with transparent uncertainty."""
from __future__ import annotations

from math import sqrt
import hashlib


def assign(visitor_id: str, experiment_id: str = "calculator_soft_gate", variant_share: float = .5) -> str:
    if not 0 <= variant_share <= 1:
        raise ValueError("Variant share must be 0 to 1")
    digest = hashlib.sha256((experiment_id + ":" + visitor_id).encode()).digest()
    return "variant" if digest[0] / 256 < variant_share else "control"


def report(events: list[dict], experiment_id: str = "calculator_soft_gate", provenance: str = "actual_local") -> dict:
    results = {}
    for arm in ("control", "variant"):
        visitors = {e["visitor_id"] for e in events if e.get("experiment_id") == experiment_id and e.get("variant") == arm and e.get("provenance") == provenance and e.get("event_type") == "landing_viewed"}
        converted = {e["visitor_id"] for e in events if e.get("experiment_id") == experiment_id and e.get("variant") == arm and e.get("provenance") == provenance and e.get("event_type") == "form_submitted"} & visitors
        n, x = len(visitors), len(converted)
        rate = x / n if n else None
        if n:
            z = 1.96
            denominator = 1 + z*z/n
            center = (rate + z*z/(2*n)) / denominator
            half = z / denominator * sqrt(rate*(1-rate)/n + z*z/(4*n*n))
            interval = [max(0, center-half), min(1, center+half)]
        else:
            interval = None
        results[arm] = {"sample_size": n, "conversions": x, "conversion_rate": rate,
                        "approx_95_interval": interval}
    a, b = results["control"]["conversion_rate"], results["variant"]["conversion_rate"]
    return {"experiment_id": experiment_id, "hypothesis": "A soft gate may improve lead capture without harming calculator completion.",
            "audience": "local calculator visitors", "primary_metric": "form submissions per landing visitor",
            "guardrails": ["calculator completion rate", "consent rate"],
            "control_definition": "Ungated results with optional contact form", "variant_definition": "Ungated results followed by a more prominent optional soft gate",
            "provenance": provenance,
            "arms": results, "absolute_uplift": b - a if a is not None and b is not None else None,
            "relative_uplift": (b - a) / a if a not in (None, 0) and b is not None else None,
            "statistical_claim": "insufficient evidence" if min(results[k]["sample_size"] for k in results) < 30 else "descriptive interval only; no significance claim"}
