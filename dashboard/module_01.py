"""Market intelligence dashboard backed by local evidence only."""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st

from src.intelligence.analyze import COMPETITORS
from src.shared.storage import LocalStore
from dashboard.style import CSS

st.markdown(CSS, unsafe_allow_html=True)

st.title("Growth Command Centre")
st.caption("Module 1 · Market, community and demand intelligence · Evidence and heuristic analysis")
db = st.sidebar.text_input("Local database", "data/observed/market_intelligence.db" if Path("data/observed/market_intelligence.db").exists() else "data/module_01.sqlite")
if not Path(db).exists():
    st.info("No local evidence yet. Run `python scripts/module_01.py --import-file data/fixtures/module_01_synthetic.json --synthetic` to view the labeled demonstration data.")
    st.stop()
store = LocalStore(db)
rows, health = store.rows(), store.health()
store.close()
if not rows:
    st.info("The local database is empty. Import evidence with the CLI.")
    st.stop()
provenances = st.sidebar.multiselect("Provenance", sorted({r["evidence"]["provenance"] for r in rows}), default=sorted({r["evidence"]["provenance"] for r in rows}))
types = st.sidebar.multiselect("Source type", sorted({r["evidence"]["source_type"] for r in rows}), default=sorted({r["evidence"]["source_type"] for r in rows}))
intents = st.sidebar.multiselect("Demand intent", sorted({r["analysis"]["intent"]["intent"] for r in rows if r["analysis"]}), default=sorted({r["analysis"]["intent"]["intent"] for r in rows if r["analysis"]}))
filtered = [r for r in rows if r["evidence"]["provenance"] in provenances and r["evidence"]["source_type"] in types and r["analysis"] and r["analysis"]["intent"]["intent"] in intents]
st.info("Observed = public evidence with recorded source. Synthetic = demonstration fixture. All scores and recommendations are deterministic heuristic analysis; no commercial outcomes or projections are shown.")
tab_pulse, tab_demand, tab_voc, tab_comp, tab_actions, tab_evidence, tab_health = st.tabs([
    "Market pulse", "Demand opportunities", "Voice of customer", "Competitors", "Community actions", "Evidence explorer", "Pipeline health"])

with tab_pulse:
    a, b, c, d = st.columns(4)
    a.metric("Evidence records", len(filtered))
    b.metric("Observed", sum(r["evidence"]["provenance"] == "observed" for r in filtered))
    c.metric("Synthetic", sum(r["evidence"]["provenance"] == "synthetic" for r in filtered))
    d.metric("High intent", sum(r["analysis"]["intent"]["intent"] in ("active_buying_intent", "alternative_seeking") for r in filtered))
    st.subheader("Buying intent distribution")
    if filtered:
        st.bar_chart(pd.Series([r["analysis"]["intent"]["intent"] for r in filtered]).value_counts())

with tab_demand:
    st.subheader("Ranked opportunities")
    for r in sorted(filtered, key=lambda x: x["analysis"]["opportunity"]["score"], reverse=True):
        e, a = r["evidence"], r["analysis"]
        with st.expander(f'{a["opportunity"]["score"]:.1f}/100 · {e["title"]} · {e["provenance"]}'):
            st.write(f'Intent: {a["intent"]["intent"]} · Confidence: {a["intent"]["confidence"]:.0%}')
            st.write(a["intent"]["reasoning"])
            st.dataframe(pd.DataFrame([{"factor": k, "points": v} for k, v in a["opportunity"]["points"].items()]), hide_index=True)
            st.link_button("View source", e["source_url"])

with tab_voc:
    st.subheader("Pain-point clusters")
    keys = ("pain_points", "jobs_to_be_done", "desired_outcomes", "existing_solutions", "objections", "frustrations", "feature_requests", "buying_criteria", "switching_triggers", "budget_signals")
    cluster = {key: sum(bool(r["analysis"]["voc"].get(key)) for r in filtered) for key in keys}
    st.bar_chart(pd.Series(cluster))
    st.subheader("Voice of customer evidence")
    for r in filtered:
        voc, e = r["analysis"]["voc"], r["evidence"]
        found = [k.replace("_", " ") for k in keys if voc.get(k)]
        if found:
            st.markdown(f'**{e["title"]}** · {e["provenance"]} · {voc["method"]} · {", ".join(found)}')
            st.caption(e["excerpt"][:300])

with tab_comp:
    st.subheader("Research candidates")
    for name in COMPETITORS:
        matches = [r for r in filtered if name in r["analysis"]["voc"].get("competitor_mentions", []) or (r["evidence"].get("competitor") or "").casefold() == name.casefold()]
        with st.expander(f"{name} · {len(matches)} evidence records"):
            if not matches:
                st.write("No evidence collected; no profile facts asserted.")
            for r in matches:
                st.markdown(f'[{r["evidence"]["title"]}]({r["evidence"]["source_url"]}) · {r["evidence"]["provenance"]}')
                st.caption(r["evidence"]["excerpt"][:300])

with tab_actions:
    st.subheader("Draft recommendations · human review required before engagement")
    for r in filtered:
        e, rec = r["evidence"], r["analysis"]["recommendation"]
        st.markdown(f'**{rec["action"].title()}** · [{e["title"]}]({e["source_url"]}) · {e["provenance"]}')
        st.caption(rec["reason"])

with tab_evidence:
    st.subheader("Source records")
    for r in filtered:
        e = r["evidence"]
        with st.expander(f'{e["title"]} · {e["source_type"]} · {e["provenance"]}'):
            st.write(e["excerpt"])
            st.write(f'Published: {e.get("published_at") or "unknown"} · Collected: {e["collected_at"]} · Method: {e["collection_method"]}')
            st.json(e.get("engagement") or {})
            st.link_button("Open source", e["source_url"])

with tab_health:
    st.subheader("Collection and pipeline health")
    st.metric("Stored evidence", len(rows))
    st.write(f'Last run: {health.get("started_at", "never")}')
    st.write(f'New records last run: {health.get("imported", 0)}')
    st.json(json.loads(health.get("errors", "[]")))
