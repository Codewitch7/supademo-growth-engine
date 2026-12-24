# Module 3 implementation

## Architecture and scope

Module 3 is an independent, local-first marketing operations workspace **for exploring Supademo demand generation**, not a Supademo product or official engagement. `studio/` is a React, Vite and Tailwind frontend. `scripts/module_03_api.py` is a loopback-only Python standard-library JSON API. `src/acquisition/` contains deterministic campaign, acquisition economics, calculator, qualification, activation, experiment and SQLite orchestration logic. The API reads Module 2 opportunity/evidence tables through a read-only SQLite connection. It writes new operational data to `data/module_03.sqlite`; it does not rewrite the 73 market evidence records or connect to hosted databases.

The shared event contract records event ID, UTC timestamp, visitor/session ID, optional lead/account/campaign/asset IDs, UTM values, event type, consent state and provenance. Event IDs are unique, so retries are idempotent. Contacts deduplicate on normalized email; companies deduplicate on normalized name. First touch is preserved, subsequent visitor touches are retained, and qualification has separate transparent fit and intent scores. The local Salesforce-compatible staging payload contains campaign, source, problem, evidence IDs/URLs, qualification explanation, suggested next action and any linked **simulated** PQL state. No Salesforce write occurs.

## Operational workflows

- **Discover:** select one of the 11 consolidated evidence-derived search questions, inspect source links, and create a campaign with stable evidence references. Four starter campaign hypotheses cover repetitive demo workload, self-service education, affordable alternatives and onboarding. These are hypotheses, not verified internal Supademo growth problems.
- **Campaigns:** distinguish demand creation from demand capture, configure secondary motion, channels, audience, offer, CTA and KPIs. Creation is measured with reach/qualified engagement as well as later outcomes; last-click revenue alone is not used to judge it.
- **Assets:** create deterministic template drafts for SEO articles, comparisons, LinkedIn, community education, newsletter, paid copy and landing copy. Edit, save, preview, approve locally and export Markdown. Newsletter subject, preview text, segment, desktop/mobile preview and tracked CTA are functional. Local preview/test click events are tracked; no email is sent.
- **Nurture:** configure sequence triggers and delays for educational, activation and conversion flows. Consented leads enroll locally on relevant form, qualification and simulated account events. `advance()` creates auditable unsent outbox records. Revoked/non-consented leads are not progressed.
- **Paid lab:** plan Google Search, LinkedIn and retargeting with user-entered CPC or CPM/CTR assumptions, keywords, negatives, creative, offer, landing URL and measurement plan. Conservative/base/optimistic scenarios and two-plan budget allocation comparisons are deterministic. Outputs include supported impressions/clicks, fractional expected funnel outcomes, pipeline, revenue, unit costs, ROAS, break-even CPC/ROAS and estimated gross profit after ads. Division by zero yields `null` rather than false precision. The model does not claim advertising benchmarks or actual spend.
- **Landing page:** a responsive Demo Revenue Leakage Calculator gives potential hours and annual capacity value before any optional form. Optional conversion assumptions produce a separate modeled revenue scenario. Capacity value is **not cash savings**, and the two benefits are never added. Control and soft-gate variant both show results before an optional contact form. Campaign-specific UTM links preserve source and campaign. Browser views, calculator actions and submissions persist through the API. The page discloses independent portfolio status.
- **Leads and activation:** validate and deduplicate leads, store explicit optional consent and timestamps, qualify with separate fit/intent rules, stage local CRM handoffs, and simulate six hypothetical product milestones. Repeated milestones score once. The proposed PQL threshold is 60/100; product events are labeled simulated and do not imply Supademo telemetry.
- **Experiments:** editable hypothesis, audience, control/variant definitions, primary metric, guardrails and traffic split. Deterministic visitor assignment and actual local landing/form events produce sample sizes, conversion rates, absolute/relative uplift and approximate intervals. The workspace withholds significance claims for small samples. Scripted demo events are labeled `synthetic_demo` and excluded from actual local experiment metrics.

## Module 2 corrections

Exact observed GEO query coverage remains **0%** because none of the five manually observed questions exactly matches a generated Module 2 question. An explicit lexical theme mapping gives **57.1% topic coverage** across seven current opportunity topics. The two measures are displayed separately; topic coverage is a rule-based proxy, not semantic equivalence or an exact AI answer match. Duplicate question rows were consolidated into **11 unique questions** while retaining their intent-specific scores and evidence in `intent_variants`. Module 2 was rerun locally: 73 evidence records, 15 observed AI responses, three synthetic AI observations, and three SEO audits remained. Streamlit now uses `dashboard/app.py` for working multipage navigation; both pages rendered without AppTest exceptions.

## Persistence and migration

Local migration `database/migrations/004_module_03.sql` prepares hosted tables only within `supademo_engine`. It was **not executed**. It includes constraints, indexes, revoked public/anonymous/authenticated privileges and RLS enabled without policies. The inactive import-ready n8n workflow `workflows/module_03_local_growth_journey.json` runs the local scripted demonstration manually in self-hosted n8n; it never sends or publishes.

## Exact launch commands (Git Bash, repository root)

Install the free local frontend packages once:

```bash
cd studio && npm install --no-audit --no-fund && cd ..
```

Start three terminals:

```bash
./.venv/Scripts/python.exe scripts/module_03_api.py --db data/module_03.sqlite --evidence-db data/observed/market_intelligence.db
```

```bash
cd studio && npm run dev
```

```bash
./.venv/Scripts/python.exe -m streamlit run dashboard/app.py --server.port 8501
```

Open `http://127.0.0.1:5173` for the Growth Studio and `http://127.0.0.1:5173/landing` for the customer-facing calculator. Open `http://127.0.0.1:8501` for detailed analytical views. Run the separate, reproducible scripted journey with:

```bash
./.venv/Scripts/python.exe scripts/module_03_demo.py --db data/module_03_connected.sqlite --evidence-db data/observed/market_intelligence.db
```

## Validation and evidence-derived outputs

On 2026-12-23, **21 focused tests passed**, covering economics, zero denominators, calculator formulas, campaign/UTM persistence, asset approval, lead/company deduplication, consent, qualification, PQL event replay, nurture progression, exact/topic GEO coverage, question consolidation, a real loopback HTTP API journey, and the connected scripted journey. `npm run build` succeeded (29 modules transformed). Streamlit AppTest reported zero exceptions for navigation and the content page. The local API returned HTTP 200 for health and four starter campaigns. The n8n JSON parsed successfully. There was **no browser-based visual validation**.

The connected demo uses an observed evidence-backed opportunity with 45 referenced records and produces one campaign, one newsletter asset, a tracked landing visit, a 168-hour / **$12,600 annual capacity** planning result, one locally qualified lead (fit 100, intent 55), a local CRM staging payload, two unsent nurture outbox items, and four unique simulated milestones totaling **65/100 PQL points**. Replay keeps the same record counts. A separate $1,000 ad scenario produces **0.1 expected customers**, explicitly fractional and simulated. Actual local experiment samples remain zero because the scripted journey is excluded.

## Limitations and Module 4 boundary

The frontend is a local development workspace and has not been visually verified in a browser. The Python API binds only to `127.0.0.1`; it has no production authentication, hosting or team permissions. Email content and community copy require human factual and policy review. Nurture records are queued locally and never sent. Paid economics rely entirely on supplied assumptions, not platform benchmarks. Product events and commercial outcomes in the connected demo are synthetic. Module 4 remains responsible for full multi-touch attribution, revenue reconciliation, hosted persistence, final Salesforce integration and broader orchestration. No paid API call, external database write, advertising spend, publishing, outreach or live CRM action occurred.
