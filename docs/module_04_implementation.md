# Module 4 implementation and portfolio handoff

## Scope and operating state

This is an independent Supademo public case study. No Supademo internal telemetry or revenue is available. The 73 observed market records, imported Reddit evidence, observed GEO captures, original content briefs and SEO/AEO audits are preserved in the original research store. The Module 4 generator writes a separate fictional SQLite dataset. Local browser leads in `data/module_03.sqlite` remain private and untouched. Migrations 001–005 are already applied to the isolated `supademo_engine` schema. No hosted project data or Salesforce metadata was written during this integration run.

The React Growth Studio is the operational surface. Streamlit remains the detailed evidence explorer. The Python loopback API owns calculations, validation and local persistence. Four inactive n8n JSON workflows call only loopback endpoints. The command centre distinguishes observed research counts from synthetic lifecycle and commercial values.

## Attribution and data flow

`event_id` deduplicates events. Events retain timestamp, visitor and session ID, optional lead/account/campaign/asset/opportunity IDs, UTM, consent state and provenance. Visitor events join to a lead only when an explicit event carries both IDs and that visitor maps to exactly one lead. Ambiguous visitors stay separate. Original source on the lead is preserved; subsequent tracked touches remain in the event history. Direct and unknown touches without a campaign are excluded from campaign credit and lead to an explicit unattributed amount. No historical touch is reconstructed.

For each eligible opportunity, first-touch allocates 100% to its earliest distinct tracked campaign, last-touch to the latest, and linear evenly across distinct tracked campaigns. Each model's allocated value sums to the attributable eligible value. Unattributed value is eligible minus attributable value. The attribution endpoint returns opportunity-level allocations, source and influence lists, model totals and coverage. These are descriptive allocations, not causal estimates. Self-reported discovery stays on the lead and is compared separately with the tracked source. It never becomes an invented tracked touch.

Commercial reporting currently counts visitors, calculator completions, leads, qualification, signup, first published demos, opportunities, pipeline and closed-won value, plus conversion rates and attribution coverage. It does not compute a real CAC or ROAS because no real spend and eligible real revenue are connected. Paid lab figures are projections from user assumptions and are never merged into actual revenue reporting. The growth recommendations explicitly withhold scale advice when only synthetic performance exists. ICE backlog uses impact × confidence × ease / 100, each input 0–10.

## Portfolio data and demo journey

Run `.\.venv\Scripts\python.exe scripts\module_04_demo.py` from the repository root. It creates or replays `data/module_04_portfolio_final.sqlite`; it never deletes the file or opens `data/module_03.sqlite`. The fixture creates 160 fictional visitors, 937 events, 54 fictional leads and 18 fictional opportunities. All contact email addresses use `example.com`. Replay uses stable event, lead and opportunity IDs. Product milestones are unique per fictional account and event type. All commercial amounts are synthetic.

Start the API with `.\.venv\Scripts\python.exe scripts\module_03_api.py --db data\module_04_portfolio_final.sqlite --evidence-db data\observed\market_intelligence.db`. Start Vite from `studio` with `npm.cmd run dev`. Start Streamlit with `.\.venv\Scripts\python.exe -m streamlit run dashboard\app.py --server.port 8501`.

Record this journey: inspect an original evidence source in Discover; select its question; inspect the campaign's problem, audience, offer and KPIs; create and preview the campaign-specific newsletter or article; copy a tracked local link; visit the calculator or relevant guide; complete the calculator without a form; optionally submit a fictional contact and self-reported discovery source; inspect consent, qualification, unsent nurture and CRM staging; simulate product milestones and PQL; open the command centre for synthetic pipeline, attribution and recommended experiments. The opportunity and revenue records are fictional fixture outcomes, separate from this browser interaction.

Original observed GEO responses are not reconstructed when unavailable. Exact question coverage and rule-based topic coverage are different measures; see Module 3 documentation. SEO/AEO audit recommendations should be interpreted with their capture dates and source URLs.

## Integration status and exact commands

### Supabase

Migrations 001?005 are already applied; do not rerun them. The read-only SSL-verified preflight inspected all 26 tables, their columns and unique keys. Every hosted table was empty at the final preview. The adapter uses `SUPADEMO_DATABASE_URL` and `SUPADEMO_SSL_ROOT_CERT` from the ignored local `.env`; certificate verification is always `sslmode=verify-full`. The existing CA certificate is reused without modifying Convert. `src/integrations/portfolio_sync.py` reads only the observed research database and the sanitized fictional portfolio database. It rejects any contact outside reserved example domains, preserves observed versus synthetic provenance, maps all 26 hosted tables, orders foreign keys, handles the composite attribution key, and reconciles opportunity and attribution amounts. The approved write path uses one PostgreSQL transaction and refuses execution without both CLI and environment guards.

The final read-only command was:

```powershell
.\.venv\Scripts\python.exe scripts\sync_supabase.py --hosted-check
```

It planned **1,622 inserts** and zero updates: 73 observed evidence records, 18 AI observations (15 observed and three synthetic), 937 synthetic lifecycle events, 54 fictional leads, 82 simulated product milestones, 18 fictional opportunities, 54 attribution allocations, 54 unsent nurture items and four local integration audits and one unscored experiment configuration, plus supporting records. The experiment's numeric zero is explicitly marked in its payload as a required storage placeholder, not a measured ICE score. The synthetic opportunity amount is **$120,500**. First-touch, last-touch and linear totals each equal $120,500; unattributed amount is zero for this fixture. Hosted amount remains zero. The local Module 3 private database is never read by this sync.

After separate approval for the hosted upload, run from the repository root:

```powershell
$env:SUPADEMO_ALLOW_HOSTED_WRITE = 'YES'
.\.venv\Scripts\python.exe scripts\sync_supabase.py --hosted-check --execute --approved-project supademo_engine
Remove-Item Env:SUPADEMO_ALLOW_HOSTED_WRITE
```

The script checks exact source keys and eligible financial totals inside its transaction and rolls back if reconciliation fails.

### Salesforce

The isolated package in `integrations/salesforce` contains 12 project-specific custom fields. A validation-only deployment in `sps-dev` succeeded: **12 components, zero component errors, 16 tests passed**. No metadata was deployed. Read-only preflight found zero fictional Account, Contact or Campaign collisions; three org duplicate rules exist (Account, Contact and Lead), and no active flow definitions or Apex triggers were found on target objects. The fictional CRM plan contains two each of Account, Campaign, Contact, Campaign Member and Opportunity, with **$12,500 synthetic opportunity value**. One contact is an illustrative PQL with local consent; the other has neither. All contacts use `example.com`, have `HasOptedOutOfEmail=true`, and retain consent separately; Campaigns are inactive.

`scripts/sync_salesforce.py --org-check` uses supported `sf` CLI commands for read-only describes, collision checks and automation checks. The custom fields are missing until the validated package is deployed. The current `sps-dev` user also has **Campaign create/update disabled** and Marketing User disabled. The guarded CRM writer refuses all writes while any required object permission is missing or target-object automation is detected. Enabling that permission on the existing user could affect unrelated SPS work, so it was not changed. A separate project-isolated permission path must be reviewed before CRM record writes can proceed.

After separate approval for metadata deployment only:

```powershell
cd integrations\salesforce
sf.cmd project deploy start --target-org sps-dev --manifest package.xml --wait 10
cd ..\..
```

Do not run the fictional record-write command until the Campaign permission issue is resolved and the read-only preflight passes. The prepared command is `$env:SUPADEMO_ALLOW_SALESFORCE_WRITE='YES'; .\.venv\Scripts\python.exe scripts\sync_salesforce.py --org-check --execute --approved-org sps-dev`. It is not part of the current approval-ready action.

### n8n

Local n8n is version 2.50.9. The four Module 4 workflows were imported once with `--activeState=false`; each remains inactive. All four were executed locally against the loopback API and sanitized fixture, and n8n recorded **success/finished** for each. The API wrote four local audit records. Inbound progression queued 54 preview-only nurture items, with no email dispatch. Market collection still uses the existing source-respecting Module 1 pipeline; the imported workflow reviews opportunities.

For a separate local n8n instance, start the portfolio API, then import the four files with `n8n.cmd import:workflow --input=workflows\<filename>.json --activeState=false` and execute each manually. The current local instance already contains them; repeating import would create duplicates. Every workflow uses loopback URLs and a run ID for replay safety. External actions remain absent.

### Slack

`scripts/slack_report.py` provides daily and weekly reports with observed market opportunities, synthetic acquisition, conversion, PQL, pipeline, attribution, recommendations and failure state. Preview with `.\.venv\Scripts\python.exe scripts\slack_report.py --cadence weekly`. `SLACK_WEBHOOK_URL` is empty, so no send occurred. The guarded sender uses a 10-second timeout and an ignored local dispatch ledger. A repeated idempotency key is suppressed; uncertain delivery is not retried automatically.

After a webhook is configured in the ignored `.env` and a separate test-send approval is given:

```powershell
$env:SUPADEMO_ALLOW_SLACK_SEND = 'YES'
.\.venv\Scripts\python.exe scripts\slack_report.py --cadence weekly --test-send --idempotency-key portfolio-test-001
Remove-Item Env:SUPADEMO_ALLOW_SLACK_SEND
```

## Privacy and publication

The portfolio generator uses reserved example contact addresses. `.gitignore` excludes SQLite databases, WAL files, environment files, private exports, key material and build artifacts. Do not include `data/module_03.sqlite`, local environment files, Salesforce org identifiers or n8n credentials in public exports. Run a residual scan before publication: `rg -n -i '(password|api[_-]?key|secret|token|@gmail\\.com|@outlook\\.com)' --glob '!*.lock*' --glob '!data/observed/**' .` and inspect every match. This scan is advisory; human review is required for publication. No publication or push was performed.

## Portfolio case study and interview notes

The commercial problem is fragmented demand signals: teams can see individual search questions, content, clicks and leads but struggle to trace which customer problem should shape an offer and what happened after acquisition. This project links public evidence to a campaign hypothesis and a relevant local resource, then records a consent-aware journey through qualification, simulated activation and fictional commercial outcomes. The architecture keeps deterministic calculations in Python, a local SQLite store for offline demonstration, React for the working surface, Streamlit for deeper research and prepared integration artifacts for later authorization.

The strongest marketing decision is offer alignment. A polished-demo problem receives a guide, repetitive live-demo work receives the calculator, competitor comparison receives an evaluation guide, and onboarding and activation receive focused checklists. Assets now carry practical steps and original source links. Attribution shows where tracked credit is allocated and where the journey is incomplete; self-report adds dark-funnel context without retroactively inventing touches.

For interviews, be ready to explain the boundary between evidence and hypothesis, why linear attribution is descriptive rather than causal, why direct/unknown traffic can remain unattributed, how identity resolution avoids merging unrelated visitors, why the fixture is separate from private local contacts, how consent gates nurture, how PQL events replay safely, and what approval and compatibility checks would precede a hosted sync or Salesforce deployment.

## Recording shot list

1. Wide opening shot of the Growth Command Centre and provenance labels.
2. Close-up of an observed question, original source link and evidence excerpt.
3. Campaign problem, mapped offer and local tracked resource preview.
4. Newsletter desktop and mobile preview, then editorial approval and export.
5. Customer-facing calculator inputs, ungated result and optional discovery question.
6. Lead detail, qualification rationale, consent and unsent nurture queue.
7. Simulated activation milestones, PQL state and fictional opportunity timeline.
8. Attribution coverage, model allocations, dark-funnel discrepancy and growth recommendation.
9. Closing architecture motion graphic showing local SQLite and inactive external integrations.

Use brief narration to state that observed research and synthetic lifecycle outcomes are separate. This repository does not include video editing functionality.

## Remaining limitations and validation

The local app is a portfolio demonstration, not production analytics. Supabase upload and Salesforce metadata deployment await explicit approval. Salesforce record synchronization additionally requires a safe resolution of the current Campaign permission gap; the validated package does not grant it. Slack needs a configured webhook and approval for a test send. No browser visual validation was performed.

At handoff, **31 focused `unittest` tests passed**, including Module 1?3 functionality, attribution, sanitized synchronization transforms, privacy rejection, CRM mapping and permission fences, Slack timeout and replay protection, and n8n structure. `npm.cmd run build` succeeded with 30 modules transformed. The four imported n8n workflows executed successfully locally and remain inactive. The final SSL-verified Supabase read-only preview reconciled 1,622 planned rows and $120,500 of fictional opportunity value. `scripts/privacy_review.py` scanned publication candidates, including observed research files, and found no nonexample email, credential-like assignment or Salesforce ID pattern. No hosted rows, Salesforce metadata or records, Slack message, commit or push were created.
