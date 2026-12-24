# Supademo Demand Intelligence & Growth Engine

An independent, local-first GTM engineering portfolio case study using public Supademo market context. It is not an official Supademo product or engagement.

The workspace connects observed market evidence, search and AI visibility research, campaign hypotheses, educational assets, a tracked calculator, local lead qualification, simulated product activation, synthetic commercial journeys and descriptive attribution. Public evidence, local interactions, fictional lifecycle data and modeled economics remain separate.

## Start the portfolio demo (PowerShell, repository root)

```powershell
.\.venv\Scripts\python.exe scripts\module_04_demo.py
.\.venv\Scripts\python.exe scripts\module_03_api.py --db data\module_04_portfolio_final.sqlite --evidence-db data\observed\market_intelligence.db
```

In another terminal:

```powershell
cd studio
npm.cmd run dev
```

Open `http://127.0.0.1:5173`. The command centre opens first. Use `http://127.0.0.1:5173/landing` for the calculator and the tracked resource links generated in Campaigns. For deeper evidence exploration, start `.\.venv\Scripts\python.exe -m streamlit run dashboard\app.py --server.port 8501` in another terminal.

The demo generator is replay-safe and uses fictional `example.com` contacts. It writes only `data/module_04_portfolio_final.sqlite`, separate from the private Module 3 database. It does not reset observed research.

## Validate

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
cd studio
npm.cmd run build
```

## Architecture

```mermaid
flowchart LR
    A[Observed public evidence] --> B[Market, SEO, GEO and AEO analysis]
    B --> C[Campaign hypotheses and assets]
    C --> D[Tracked local acquisition experience]
    D --> E[Lead, consent and qualification]
    E --> F[Simulated activation and PQL]
    F --> G[Synthetic opportunity and revenue]
    D --> H[Attribution and growth decisions]
    G --> H
    H --> I[Growth Command Centre]
    I -. approval required .-> J[Supabase / Salesforce / Slack]
```

The React Growth Studio uses the loopback Python API and SQLite. Streamlit provides deeper analysis. Migrations 001–005 are already applied to the isolated hosted `supademo_engine` schema; no project rows have been uploaded. The final SSL-verified sync preview plans 1,622 rows from observed research and fictional portfolio data, with $120,500 of clearly synthetic opportunity value. Four Module 4 n8n workflows were imported and executed locally, then verified inactive. The 12-field isolated Salesforce package passed validation only; CRM record writes are blocked by missing Campaign permission. Slack remains preview-only because its webhook is unset.

Preview integrations without external writes:

```powershell
.\.venv\Scripts\python.exe scripts\sync_supabase.py --hosted-check
.\.venv\Scripts\python.exe scripts\sync_salesforce.py --org-check
.\.venv\Scripts\python.exe scripts\slack_report.py --cadence weekly
.\.venv\Scripts\python.exe scripts\privacy_review.py
```

See [Module 4 implementation](docs/module_04_implementation.md) for methodology, exact integration steps, limitations, demonstration guide, case study and recording shot list.
