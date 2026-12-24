"""Hypothetical product milestones and PQL progression."""
from __future__ import annotations

from datetime import datetime, timezone

DEFAULT_POINTS = {"account_created": 5, "first_demo_created": 15, "first_demo_published": 25,
                  "demo_embedded_or_shared": 20, "external_demo_engagement": 20, "team_member_invited": 15}


def pql(events: list[dict], *, points: dict | None = None, threshold: int = 60) -> dict:
    points = points or DEFAULT_POINTS
    if any(v < 0 for v in points.values()) or threshold < 0:
        raise ValueError("Points and threshold must be nonnegative")
    milestones = {e["event_type"] for e in events if e.get("event_type") in points}
    score = min(100, sum(points[k] for k in milestones))
    first = next((e.get("timestamp") for e in sorted(events, key=lambda x: x.get("timestamp", "")) if e.get("event_type") == "account_created"), None)
    activation = next((e.get("timestamp") for e in sorted(events, key=lambda x: x.get("timestamp", "")) if e.get("event_type") in ("first_demo_published", "demo_embedded_or_shared")), None)
    time_to_value = None
    if first and activation:
        time_to_value = max(0, (datetime.fromisoformat(activation.replace("Z", "+00:00")) - datetime.fromisoformat(first.replace("Z", "+00:00"))).total_seconds() / 3600)
    return {"score": score, "threshold": threshold, "is_pql": score >= threshold,
            "milestones": sorted(milestones), "signup_at": first, "activated_at": activation,
            "time_to_value_hours": time_to_value, "provenance": "simulated_product_activity",
            "limitations": "Illustrative event weights; no Supademo internal telemetry."}
