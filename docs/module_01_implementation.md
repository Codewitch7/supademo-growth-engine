# Module 1 implementation

## Scope and architecture

Module 1 is a local-first market intelligence pipeline. `src/shared/evidence.py` defines the evidence contract and stable content-derived IDs; `src/collection/collectors.py` handles manual CSV/JSON imports and permitted public HTML, including Reddit pages where robots rules allow them. `src/intelligence/analyze.py` supplies deterministic VOC extraction, intent classification, weighted scoring, draft recommendations and evidence-linked competitor research profiles. `src/shared/storage.py` persists evidence and analysis in SQLite. `scripts/module_01.py` orchestrates ingestion, analysis, replay and reporting. `dashboard/module_01.py` reads the local database. These shared modules can be reused by Modules 2–4.

The local migration `database/migrations/002_module_01.sql` creates tables solely in `supademo_engine`. It was **not applied** to a hosted database. It revokes public, anonymous and authenticated grants, enables RLS with no policies, and adds constraints and indexes. A privileged operator would need to apply it separately after review. The CLI never connects to hosted Supabase.

## Data integrity and collection

Each evidence record stores URL, title, excerpt, source type, publication and collection dates, engagement, collection method and provenance. `observed` imports should contain actual public evidence; `synthetic` imports are demonstrations. The CLI does not automatically verify claims in a manual import. Source excerpts are bounded to 3,000 characters. Evidence IDs hash normalized URL and excerpt; SQLite uses an insert-ignore key, so replay adds no duplicate records. Analysis is regenerated through upsert. Collection attempts are cached for one day. Failed or robots-disallowed requests are recorded as pipeline errors without crashing the run. HTTP collection does not follow redirects, and it does not support login or bypass mechanisms. A missing/unavailable robots file causes collection to stop.

The fixture in `data/fixtures/module_01_synthetic.json` contains four **synthetic** examples hosted under `example.org` identifiers. Its URLs are labels, not observed sources. No real public evidence was collected during implementation. Reddit is the primary intended community input; manual Reddit exports can be imported even when live page collection is disallowed.

## Analysis

The classifier covers problem awareness, educational research, solution discovery, product comparison, alternative seeking, active buying intent, competitor dissatisfaction, implementation questions, feature requests and general discussion. It reports matched phrases, confidence and insufficient evidence. VOC fields include pain, jobs, outcomes, existing solutions, objections, frustrations, requests, criteria, switching, budget, competitor mentions, vocabulary and sentiment. Heuristic output is labeled `heuristic`. Optional DeepSeek output is labeled `ai_generated`, requires structured fields and evidence references, and falls back to heuristics on provider/validation failures. Common prompt-injection commands are removed before heuristic matching; raw evidence is still retained for inspection.

The transparent score uses configurable nonnegative factor weights and deterministic 0–100 points. Missing publication dates give zero recency points; absent corroboration gives zero recurrence points. Engagement is displayed as popularity metadata and does not contribute to buying intent or score. Recommendations remain draft and require human review before any external engagement. No posting integration exists. Candidate competitors (Navattic, Storylane, Arcade, Walnut, Loom, Scribe) appear only when evidence mentions them; no direct competitor status or claims are inferred without a source.

## Commands

From the repository root, after installing `requirements.txt` in a virtual environment:

```powershell
.venv\Scripts\python.exe scripts/module_01.py --import-file data/fixtures/module_01_synthetic.json --synthetic
.venv\Scripts\python.exe -m streamlit run dashboard/module_01.py
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For real manual evidence, use `--import-file path/to/evidence.csv` or JSON without `--synthetic`. Required fields: `source_url,title,excerpt,source_type,collection_method`; optional fields: `published_at,collected_at,engagement,competitor,provenance`. For permitted public HTML, pass `--url https://...` (Reddit URLs are identified automatically). Provider adapters in `src/integrations/optional_ai.py` support `--exa-query` and `--deepseek`, but require both a configured key and `--allow-paid-api`; no provider calls were made during implementation. The included n8n workflow is a manual, inactive self-hosted Execute Command workflow for the synthetic fixture. Its command assumes the n8n process runs from this repository and that Execute Command is enabled.

## Validation and limitations

On 2026-12-22, six focused tests passed: deduplication/provenance, intent and sparse evidence, score and missing data, AI failure and untrusted content, pipeline replay, and malformed imports. Python syntax compilation passed for the dashboard, CLI and core modules. The CLI executed successfully with four fixture records; replay reported `new_evidence: 0`, `evidence_count: 4`, and no errors. Dashboard syntax was checked, but browser rendering was not exercised.

The heuristic extractor is deliberately conservative and may miss nuanced language or produce ambiguous classifications. Candidate competitor profile fields are only excerpts selected by basic source/title rules, not verified structured facts. Public HTML collection may be blocked by robots or site policy; manual imports are the reliable fallback. The local SQLite store is suitable for development, not multiuser production. No live API, database, outreach, publishing, advertising or Salesforce actions were performed.
