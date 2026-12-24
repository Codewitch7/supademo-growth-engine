"""Credential-free Slack report formatting. This module never sends messages."""
from __future__ import annotations


def format_report(report: dict, recommendations: list[dict], cadence: str = "daily", *,
                  market_opportunities: list[dict] | None = None, integration_failures: list[str] | None = None) -> str:
    if cadence not in ("daily", "weekly"):
        raise ValueError("Cadence must be daily or weekly")
    counts = report["counts"]
    coverage = report["attribution"]["coverage"]
    market = market_opportunities or []
    market_line = "; ".join(f"{item.get('question', 'Unknown question')} (evidence-linked proxy)" for item in market[:3]) or "No new reviewed market opportunity in this preview"
    failures = "; ".join(integration_failures or []) or "None recorded in this local preview"
    return "\n".join([
        f"*Growth intelligence | {cadence} | {report['provenance']}*",
        "Independent portfolio case study. All lifecycle and commercial figures below are synthetic.",
        f"Observed market opportunities: {market_line}.",
        f"Demand / acquisition: {counts['landing_viewed']} visits; {counts['calculator_completed']} lead magnet completions.",
        f"Conversion: {report['leads']} leads; {counts['qualified_lead']} qualified events.",
        f"Activation: {counts['signup']} simulated signups; {counts['first_demo_published']} first demos published; {report.get('pqls', 0)} illustrative PQLs.",
        f"Commercial: {report['opportunities']} fictional opportunities; ${report['pipeline']:,.0f} fictional pipeline; ${report['revenue']:,.0f} fictional revenue.",
        f"Attribution: {coverage:.1%} tracked-value coverage." if coverage is not None else "Attribution: insufficient eligible opportunities.",
        "Recommendations: " + "; ".join(item["title"] for item in recommendations[:3]),
        "Growth experiments: " + "; ".join(item.get("action", item["title"]) for item in recommendations[:3]),
        f"Integration failures: {failures}. No live CRM or hosted database action is enabled.",
    ])
