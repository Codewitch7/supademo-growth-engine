"""Module 2 local-first search, SEO, GEO, AEO and content dashboard."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st

from dashboard.style import CSS
from src.seo.ai_visibility import metrics
from src.shared.module_02_store import ModuleTwoStore

st.markdown(CSS, unsafe_allow_html=True)
st.title("Search & Content Intelligence")
st.caption("Module 2 · Evidence-derived proxies, observed AI visibility and human-review content planning")
db = st.sidebar.text_input("Local evidence database", "data/observed/market_intelligence.db")
if not Path(db).exists():
    st.info("Run `python scripts/module_02.py --db data/observed/market_intelligence.db` from the repository root.")
    st.stop()
store = ModuleTwoStore(db)
search = store.all("m2_search_opportunity")
reviews = store.all("m2_evidence_review")
observations = store.all("m2_ai_observation")
seo = store.all("m2_seo_audit")
aeo = store.all("m2_aeo_audit")
briefs = store.all("m2_content_brief")
calendar = store.all("m2_editorial_queue")
store.close()
if not search:
    st.info("No Module 2 analysis yet. Run the Module 2 CLI first.")
    st.stop()
intents = sorted({o["search_intent"] for o in search})
topics = sorted({o["topic"] for o in search})
provenances = sorted({p for o in search for p in o["provenance"]})
chosen_intents = st.sidebar.multiselect("Search intent", intents, default=intents, format_func=lambda x: x.replace("_", " ").title())
chosen_topics = st.sidebar.multiselect("Topic cluster", topics, default=topics, format_func=str.title)
chosen_provenance = st.sidebar.multiselect("Evidence provenance", provenances, default=provenances, format_func=str.title)
filtered = [o for o in search if o["search_intent"] in chosen_intents and o["topic"] in chosen_topics and set(o["provenance"]) & set(chosen_provenance)]
ids = {o["id"] for o in filtered}
st.info("Opportunity and readiness scores are deterministic proxies. No search volume, keyword difficulty, traffic or ranking prediction is shown. Synthetic AI observations are never treated as actual platform output.")
tab_search, tab_seo, tab_ai, tab_aeo, tab_content, tab_brief, tab_calendar = st.tabs([
    "Search demand", "Technical SEO", "AI visibility", "AEO readiness", "Content ranking", "Brief explorer", "Editorial calendar"])

with tab_search:
    a, b, c = st.columns(3)
    a.metric("Search questions", len(filtered))
    b.metric("Distinct topics", len({o["topic"] for o in filtered}))
    c.metric("Sources reviewed", len(reviews))
    st.subheader("Topic clusters")
    st.bar_chart(pd.Series(Counter(o["topic"] for o in filtered)).sort_values(ascending=False))
    for op in sorted(filtered, key=lambda x: -x["score_proxy"]):
        with st.expander(f'{op["score_proxy"]:.1f}/100 · {op["question"]}'):
            st.write(f'{op["topic"].title()} · {op["search_intent"].title()} · {op["stage"].replace("-", " ").title()}')
            st.write("Intent variants and their evidence proxy scores:")
            st.dataframe(pd.DataFrame([{"intent": v["intent"].replace("_", " ").title(), "stage": v["stage"],
                                       "score proxy": v["score_proxy"], "evidence records": v["evidence_count"]}
                                      for v in op.get("intent_variants", [])]), hide_index=True)
            st.write(f'Evidence: {op["evidence_count"]} records, {op["distinct_source_count"]} distinct source URLs/discussions')
            st.write("Score factors:", op["factors"])
            for url in op["source_urls"]:
                st.link_button(url.split("/")[2], url)

with tab_seo:
    st.subheader("Technical SEO audit")
    if not seo:
        st.info("No audits yet. Run the CLI with `--html path/to/local.html` or an explicitly authorized `--url`.")
    for item in seo:
        with st.expander(f'{item["page_url"]} · {item.get("provenance", "unknown")}'):
            st.write("Titles:", item["title"])
            st.write("Descriptions:", item["meta_descriptions"])
            st.write("Canonical:", item["canonical"])
            st.write("Robots directives:", item["robots_directives"])
            st.write("Sitemaps declared:", item["sitemaps_declared"])
            st.write("Internal links:", item["internal_link_count"])
            st.write("Structured data:", item["structured_data_types"])
            for finding in item["findings"]:
                st.markdown(f'**{finding["priority"].title()} · {finding["code"].replace("_", " ").title()}** — {finding["explanation"]}. {finding["recommendation"]}')
            st.caption(item["limitations"])

with tab_ai:
    selected = st.selectbox("Observation provenance", ["observed", "synthetic"], format_func=lambda x: x.title())
    visible = [r for r in observations if r["provenance"] == selected]
    summary = metrics(visible, expected_queries=[o["question"] for o in filtered], expected_topics=[o["topic"] for o in filtered])
    st.caption(f'{selected.title()} observations · dates: {", ".join(summary["observation_dates"]) or "none"} · sample size: {summary["sample_size"]}')
    x, y, z, q = st.columns(4)
    for column, label, key in ((x, "Brand mention rate", "brand_mention_rate"), (y, "Recommendation rate", "recommendation_rate"),
                               (z, "Competitor share", "competitor_share_of_mentions"), (q, "Query coverage", "query_coverage")):
        value = summary[key]
        column.metric(label, "Insufficient data" if value is None else f"{value:.0%}")
    st.write("Citation frequency:", "Insufficient data" if summary["citation_frequency"] is None else f'{summary["citation_frequency"]:.0%}')
    st.write("Topic coverage (lexical theme mapping):", "Insufficient data" if summary["topic_coverage"] is None else f'{summary["topic_coverage"]:.0%}')
    st.caption("Exact question coverage compares wording. Topic coverage uses explicit lexical themes and does not imply an exact answer match.")
    st.subheader("Visibility by intent and use case")
    st.json({"intent": summary["by_intent"], "use_case": summary["by_use_case"]})
    st.subheader("Competitor citation analysis")
    st.json({"competitor_mentions": dict(Counter(c for r in visible for c in r["competitor_mentions"])),
             "citation_urls": summary.get("citation_url_counts", {})})

with tab_aeo:
    st.subheader("Answer-readiness audits")
    if not aeo:
        st.info("No AEO audit yet. Add a local HTML fixture with `--html`.")
    for item in aeo:
        with st.expander(f'{item["score_proxy"]:.0f}/100 · {item["page_url"]} · {item.get("provenance", "unknown")}'):
            st.json(item["factors"])
            for suggestion in item["recommendations"]:
                st.write("•", suggestion)
            st.caption(item["limitations"])

with tab_content:
    ranked = [b for b in briefs if b["id"] in ids]
    for b in sorted(ranked, key=lambda x: -x.get("content_score_proxy", 0)):
        op = next(o for o in filtered if o["id"] == b["id"])
        st.markdown(f'**{b["content_score_proxy"]:.1f}/100 content proxy · {b["suggested_title"]}**')
        st.caption(f'{b["format"]} · {b["buying_stage"]} · {len(b["evidence_ids"])} evidence records · {", ".join(b["provenance"])} · {b["visibility_gap_status"]}')

with tab_brief:
    available = [b for b in briefs if b["id"] in ids]
    if available:
        chosen = st.selectbox("Content brief", available, format_func=lambda b: b["suggested_title"])
        st.write("Audience:", chosen["target_audience"])
        st.write("Problem:", chosen["customer_problem"])
        st.write("Format:", chosen["format"])
        st.write("Outline:", chosen["outline"])
        st.write("Supporting questions:", chosen["supporting_questions"])
        st.write("Customer vocabulary:", chosen["customer_vocabulary"])
        st.write("Differentiation:", chosen["differentiation_angle"])
        st.write("Internal links:", chosen["internal_linking_recommendations"])
        st.write("CTA:", chosen["relevant_cta"])
        st.write("Distribution:", chosen["channel_recommendations"])
        st.write("Success metrics:", chosen["success_metrics"])
        st.write("Evidence IDs:", chosen["evidence_ids"])
        for url in chosen["source_urls"]:
            st.link_button(url.split("/")[2], url)
        st.warning("Draft for human review. Verify claims and source permissions before publication or outreach.")

with tab_calendar:
    st.subheader("Human-review editorial queue")
    shown = [c for c in calendar if c["brief_id"] in ids]
    st.dataframe(pd.DataFrame([{"Target date": c["target_date"], "Content": next((b["suggested_title"] for b in briefs if b["id"] == c["brief_id"]), c["brief_id"]),
                               "Channel": c["channel"], "Status": c["status"], "Approval required": c["approval_required"]} for c in sorted(shown, key=lambda c: c["target_date"])]), hide_index=True)
