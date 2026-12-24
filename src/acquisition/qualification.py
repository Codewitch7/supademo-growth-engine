"""Separate fit and intent rules for a CRM-ready local handoff."""
from __future__ import annotations


def qualify(lead: dict, events: list[dict]) -> dict:
    fit, intent = 0, 0
    reasons = []
    company = (lead.get("company") or "").strip()
    if company:
        reasons.append("company supplied; company fit unverified (+0 fit)")
    if lead.get("role") in ("Marketing", "Sales", "Growth", "Product", "Revenue Operations"):
        fit += 25; reasons.append("relevant team role (+25 fit)")
    if lead.get("company_size") in ("11-50", "51-200", "201-1000", "1000+"):
        fit += 20; reasons.append("B2B team size supplied (+20 fit)")
    if lead.get("business_email"):
        fit += 15; reasons.append("business email (+15 fit)")
    if lead.get("problem"):
        fit += 20; reasons.append("customer problem supplied (+20 fit)")
    kinds = {e["event_type"] for e in events}
    if "calculator_completed" in kinds:
        intent += 30; reasons.append("calculator completed (+30 intent)")
    if "form_submitted" in kinds:
        intent += 25; reasons.append("form submitted (+25 intent)")
    if "cta_clicked" in kinds:
        intent += 15; reasons.append("CTA clicked (+15 intent)")
    if "signup" in kinds:
        intent += 30; reasons.append("account signup (+30 intent)")
    status = "qualified" if fit >= 50 and intent >= 50 else "nurture" if fit >= 30 or intent >= 30 else "review"
    return {"fit_score": min(100, fit), "intent_score": min(100, intent), "status": status,
            "reasoning": reasons, "rules_version": "hypothesis_v1", "recommended_next_action":
            "prepare human-reviewed sales follow-up" if status == "qualified" else "offer relevant education with consent" if status == "nurture" else "review evidence manually"}
