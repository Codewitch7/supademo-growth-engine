# Module 2 implementation

## Architecture and data integrity

Module 2 extends the local-first Module 1 pipeline. `src/intelligence/evidence_review.py` adds **derived** source reviews. Original evidence payloads and provenance remain intact. Reviews use exact/subdomain checks and content indicators to distinguish community discussions, vendor claims, editorial comparisons, customer review pages, documentation and unverified web pages. G2 comparison pages are classified as editorial comparisons, not customer testimony. Quality and relevance proxies are capped for Exa highlight snippets, manual paraphrases and synthetic fixtures. Ambiguous/vendor/editorial sources are flagged for human review. These classifications are rules, not verification of page claims.

Module 1 recurrence now counts distinct discussion URLs or source URLs for each vocabulary topic, collapsing Reddit comments in one thread and URL query variants. Replaying Module 1 on the observed database regenerated analysis without changing its 73 evidence records.

`src/seo/search_demand.py` derives question candidates, clusters, search intents and buying stages from evidence, and ranks them with a configurable deterministic proxy: relevance 35%, evidence quality 30%, intent 25%, distinct-source corroboration 10%. Generated questions are hypotheses for research, not observed search queries. No search volume, difficulty, traffic or ranking estimates are created. `src/content/planning.py` combines search proxies, independent evidence and matching AI observations to rank draft content ideas. An absent AI observation contributes **zero** visibility-gap points, not a presumed gap. Synthetic observations cannot create gaps for observed-evidence briefs. Briefs carry source URLs and evidence IDs, format, audience, outline, questions, vocabulary, CTA, linking, channels and success metrics. The editorial queue stays in `draft_human_review`; there is no publishing or outreach integration.

`src/seo/audit.py` performs single-page title, description, heading, canonical, robots, sitemap, link, JSON-LD, image-alt and language checks. It detects duplicate metadata across audited pages and broken anchors/local fixture links. Public URL audits require `--authorize-url-audit`, honor robots rules, do not follow redirects, and have timeouts. They do not crawl an entire site. External link status and actual search index status are not claimed. AEO checks eight structural answer-readiness signals, with improvement suggestions and no ranking promise.

`src/seo/ai_visibility.py` accepts manual CSV/JSON observations. Required fields are question, platform, model, observation date, method and provenance; list fields include brand/competitor mentions, recommendations and citation URLs. Observed records cannot have a synthetic/simulation method. Rates include sample sizes, dates, query coverage and intent/use-case breakdowns. No consumer AI interface is automated. The included fixture is explicitly synthetic and uses `synthetic_evaluation`, not a named live AI platform.

`src/shared/module_02_store.py` adds SQLite tables alongside the original evidence database. Generated search, content and queue rows use stable IDs and are reconciled on replay; source evidence and AI observations are never removed by that reconciliation. Existing queue dates/status survive replay. Migration `database/migrations/003_module_02.sql` is prepared only; it was **not applied** to hosted Supabase. It creates tables only in `supademo_engine`, revokes public/anonymous/authenticated access, and enables RLS with no public policies. The inactive import-ready workflow in `workflows/module_02_content_review.json` has a manual trigger and one local Execute Command node; it assumes self-hosted n8n starts in the repository root with that node enabled.

## Launch from Git Bash

Run from the repository root:

```bash
./.venv/Scripts/python.exe scripts/module_02.py --db data/observed/market_intelligence.db --html data/fixtures/module_02_seo_synthetic.html --observations data/fixtures/module_02_ai_visibility_synthetic.json
./.venv/Scripts/python.exe -m streamlit run dashboard/module_02.py
./.venv/Scripts/python.exe -m unittest discover -s tests -v
```

To regenerate the corrected Module 1 recurrence without new collection:

```bash
./.venv/Scripts/python.exe scripts/module_01.py --db data/observed/market_intelligence.db --report data/module_01_report.json
```

For a real manual AI observation import, pass `--observations path/to/observations.csv` or JSON. Use `--url https://public.example/page --authorize-url-audit` only after deciding to audit that public page. No public URL audit or paid API call was made during implementation.

## Validation and observed outputs

On 2026-12-22, all 12 tests across Modules 1 and 2 passed. Module 2 tests cover source classification and thread deduplication, search intent and missing corroboration, technical SEO and AEO extraction, AI metric arithmetic and provenance, brief references and absent visibility evidence, and replay without source-evidence changes. Python compilation passed for both dashboards and CLIs. The n8n JSON is structurally valid. The dashboard was syntax-checked; browser rendering was not exercised.

The run against `data/observed/market_intelligence.db` reviewed all **73 evidence records** and produced **20 evidence-derived search opportunities** and **20 draft content briefs**. Derived source categories: 17 community discussions, 14 vendor claims, 27 editorial comparisons and 15 unverified web pages. The synthetic HTML fixture produced one SEO and one AEO audit. There are **zero observed AI search observations**, so observed visibility rates are unavailable. Three synthetic observation rows appear locally: two from the final fixture and one retained from an intermediate fixture run; they remain labeled synthetic. No real AI platform visibility claim follows from them.

## Limitations and remaining work

Source classification is domain/title based and needs human review for ambiguous pages. Exa highlights and manual Reddit paraphrases are incomplete evidence. Search questions and content formats are heuristic candidates; an editor must confirm audience fit, differentiation, product claims, citations, legal permissions and current facts. The technical auditor checks only a specified page or local fixture and does not verify external links, search index coverage or schema validity against a search engine. AI observations must be entered from an authorized manual observation process; no actual ChatGPT, Gemini, Perplexity or other platform sample was collected here. Hosted migration, public URL auditing, editorial approval and publication remain pending external authorization or review.
