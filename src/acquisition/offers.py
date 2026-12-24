"""Local, usable resources matched to evidence-derived customer problems."""

RESOURCES = {
    "calculator": {"offer": "Demo Revenue Leakage Calculator", "cta": "Estimate demo capacity", "title": "Estimate live demo capacity", "steps": ["Enter your current live demo volume and duration.", "Choose a conservative replaceable share.", "Review time capacity separately from any revenue scenario."]},
    "demo-guide": {"offer": "First interactive demo guide", "cta": "Plan a polished demo", "title": "Plan a polished interactive demo", "steps": ["Pick one buyer task and one clear outcome.", "Write a five-step story: context, action, result, proof, next step.", "Remove unnecessary clicks and jargon.", "Ask a colleague to complete the walkthrough without help."]},
    "comparison-guide": {"offer": "Interactive demo evaluation guide", "cta": "Compare options", "title": "Compare interactive demo options", "steps": ["List required workflows and distribution channels.", "Compare editing effort, accessibility, analytics and governance.", "Test each option with the same sample walkthrough.", "Record limitations, pricing and evidence dates before deciding."]},
    "onboarding-guide": {"offer": "Interactive onboarding guide", "cta": "Map an onboarding path", "title": "Map a useful onboarding path", "steps": ["Choose the first valuable customer action.", "Show only the steps required to reach it.", "Add a recovery path for stalled users.", "Measure completion and time to first value."]},
    "activation-guide": {"offer": "First demo creation and publishing checklist", "cta": "Create your first demo", "title": "From first draft to published demo", "steps": ["Choose one narrow use case.", "Create and review the walkthrough.", "Publish to a safe preview destination.", "Share it with a test viewer and inspect where they stop."]},
}


def offer_for(problem: str, topic: str = "") -> dict:
    value = (problem + " " + topic).lower()
    if any(x in value for x in ("repetitive", "live demo", "sales demo")):
        key = "calculator"
    elif any(x in value for x in ("alternative", "competitor", "compar", "pricing")):
        key = "comparison-guide"
    elif "onboard" in value:
        key = "onboarding-guide"
    elif "activat" in value or "publish" in value:
        key = "activation-guide"
    else:
        key = "demo-guide"
    return {"slug": key, **RESOURCES[key]}
