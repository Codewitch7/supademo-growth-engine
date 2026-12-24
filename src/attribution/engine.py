"""Deterministic, provenance-aware attribution. No causal claims are implied."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

TOUCH_TYPES = {"content_viewed", "campaign_clicked", "cta_clicked", "landing_viewed", "newsletter_test_clicked"}
DIRECT = {"", "direct", "unknown", "none"}


def resolve_journeys(events: list[dict]) -> dict[str, list[dict]]:
    """Join a visitor to a lead only through an explicit lead-bearing event."""
    owners: dict[str, set[str]] = defaultdict(set)
    for event in events:
        if event.get("lead_id") and event.get("visitor_id"):
            owners[event["visitor_id"]].add(event["lead_id"])
    journeys: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        visitor = event.get("visitor_id")
        lead = event.get("lead_id")
        if lead:
            key = "lead:" + lead
        elif visitor and len(owners[visitor]) == 1:
            key = "lead:" + next(iter(owners[visitor]))
        else:
            key = "visitor:" + str(visitor or event.get("event_id"))
        journeys[key].append(event)
    for journey in journeys.values():
        journey.sort(key=lambda e: (e.get("timestamp", ""), e.get("event_id", "")))
    return dict(journeys)


def touch_key(event: dict) -> str | None:
    if event.get("event_type") not in TOUCH_TYPES:
        return None
    source = (event.get("utm") or {}).get("source") or event.get("source") or ""
    campaign = event.get("campaign_id") or (event.get("utm") or {}).get("campaign")
    if not campaign and str(source).lower() in DIRECT:
        return None
    return str(campaign or "channel:" + str(source))


def attribution(events: list[dict], opportunities: list[dict], provenance: str) -> dict:
    scoped = [e for e in events if e.get("provenance") == provenance]
    journeys = resolve_journeys(scoped)
    results = []
    totals = {m: defaultdict(Decimal) for m in ("first_touch", "last_touch", "linear")}
    eligible = Decimal(0)
    attributed = Decimal(0)
    for opportunity in opportunities:
        if opportunity.get("provenance") != provenance:
            continue
        amount = Decimal(str(opportunity.get("amount", 0)))
        if amount < 0:
            raise ValueError("Opportunity amount cannot be negative")
        eligible += amount
        key = "lead:" + str(opportunity.get("lead_id"))
        cutoff = opportunity.get("created_at", "9999")
        touches = [e for e in journeys.get(key, []) if e.get("timestamp", "") <= cutoff and touch_key(e)]
        # Same campaign can appear repeatedly in the journey; linear weights use distinct touches.
        unique = list(dict.fromkeys(touch_key(e) for e in touches))
        allocation = {"first_touch": {}, "last_touch": {}, "linear": {}}
        if unique:
            allocation["first_touch"] = {unique[0]: amount}
            allocation["last_touch"] = {unique[-1]: amount}
            share = amount / len(unique)
            allocation["linear"] = {key: share for key in unique}
            attributed += amount
            for model, shares in allocation.items():
                for campaign, value in shares.items():
                    totals[model][campaign] += value
        results.append({"id": opportunity["id"], "lead_id": opportunity.get("lead_id"),
                        "amount": float(amount), "stage": opportunity.get("stage"),
                        "touches": unique, "sourced_by": unique[0] if unique else None,
                        "influenced_by": unique[1:], "allocations": {m: {k: float(v) for k, v in a.items()} for m, a in allocation.items()},
                        "coverage": "tracked" if unique else "unattributed"})
    return {"provenance": provenance, "eligible_amount": float(eligible), "attributed_amount": float(attributed),
            "unattributed_amount": float(eligible - attributed), "coverage": float(attributed / eligible) if eligible else None,
            "models": {m: {k: float(v) for k, v in values.items()} for m, values in totals.items()},
            "opportunities": results, "methodology": "Descriptive tracked-touch allocation; not proof of causation."}
