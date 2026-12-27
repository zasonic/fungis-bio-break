# Persistent Implementation Status Record (`v0.7.0`)

Maintained per Section 28 so future contributors and autonomous coding agents can resume or extend work without re-auditing the repository.

## Completed & Verified (`100%` Operational in `v0.7.0`)

- **Core Biodiversity & Chemistry Foundation (`v0.1.0–v0.5.0` Retained):**
  - `121` curated sources (`registry/sources.yaml`), `25` zero-auth executable connectors, `6` versioned `fbb fetch` recipes, `7` declarative domain packs (`registry/packs.yaml`), SSSOM crosswalk builder (`crosswalk.py`), FAIR exporters (`export.py`), `--commercial-safe` rights gate (`rights.py`), cryptographic bundle verifier (`verify.py`), and stdio MCP server (`mcp_server.py`).
- **Universal `.txt` Variable, Column, & Migration Manifests (`src/fungis_bio_break/schema_manifest.py`):**
  - Every database pull (`runner.py`), dataset recipe download (`fetch.py`), domain pack (`packs.py`), FAIR/DuckDB export (`export.py`), AACT snapshot import (`pharma/aact_loader.py`), and 38-table SQLite/Gold warehouse (`pharma/warehouse.py`) automatically emits `variables_schema.txt` (or `<warehouse_stem>_variables.txt`) cataloging tables, column names, nested JSON/XML variable paths, inferred SQL/Python types, nullability/coverage, primary/foreign keys, and target consolidation mappings.
  - CLI `fbb variables <targets...> [--output PATH]` and MCP tool `export_variables_txt` consolidate multiple pulled databases into one unified cross-database migration catalog, and `fbb verify` audits `variables_schema.txt` headers offline.
- **Pharmaceutical Research Intelligence Platform (`src/fungis_bio_break/pharma/`):**
  - `models.py` — Bitemporal envelopes, microbial origin & BGC lineage models, PICOTS & numerical measurements, `S01–F12–U05` outcomes, 13D similarity, and 7D uncollapsed Bayesian schemas (`17` exported Draft 2020-12 JSON Schemas in `schemas/`).
  - `warehouse.py` — 38-table SQLite/FTS5 Silver & Gold bitemporal warehouse with SHA-256-checked SQL migrations, `clinical_observations` persistence for arm-level trial results & p-values, `get_trials_as_of()`, `audit_temporal_leakage()` (redacting post-cutoff `outcome_measures` and `adverse_event_summary`), immutable forecast/override ledgers, companion `<stem>_variables.txt`, and JSONL + optional DuckDB/Parquet Gold exports.
  - `aact_loader.py` — Pipe-delimited (`|`), TSV, CSV, and `.zip` CTTI AACT relational snapshot loader (`fbb pharma import-aact` / MCP `pharma_import_aact`) joining `studies`, `designs`, `sponsors`, `conditions`, `interventions`, `design_groups`, `design_outcomes`, `eligibilities`, `brief_summaries`, `result_groups`, `outcomes`, `outcome_counts`, `outcome_measurements`, and `outcome_analyses` with bitemporal cutoff enforcement.
  - Deep Clinical & Bibliographic Parsers — `ClinicalTrials.gov` `resultsSection.outcomeMeasuresModule` + `adverseEventsModule` parser (`clinicaltrials_gov.py`) and `PubMed` `efetch.fcgi` XML structured abstract, `<DataBankList>` `NCT`, MeSH, chemical, funding, and retraction parser (`pubmed.py`), feeding directly into `extraction.py` and `outcomes.py` (`S01` vs `F01`/`F06`).
  - `ai_runtime.py` & `registry/models.yaml` — `32` revision-pinned Hugging Face models (`20` bio + `12` medical), hardware probe, proprietary cloud host blocker, memory budget guards, sequential load/unload, and pretraining memorization flags.
  - `resolution.py`, `roles.py`, `retrieval.py`, `verification.py`, `fda.py`, `outcomes.py`, `similarity.py`, `stats.py`, `bayesian.py`, `evaluation.py`, `reviews.py`, `workflow.py`, `dashboard.py` — Full 19-role, eCTD Modules 1–5, 13D similarity, 7D Bayesian, adversarial challenger, and 6-view interactive HTML explorer stack (`86` passing tests at `81.26%` branch coverage).

## Partially Implemented / Optional Extensions

- **In-Process Weight Execution (`[local-ai]` extra):** `SequentialModelManager` executes `transformers` weights locally when cached on disk or connects to a local `vLLM` / `llama.cpp` server, and falls back seamlessly to deterministic projections/rules when ML weights are not installed.
- **DuckDB/Parquet Warehouse Mirror (`[analytics]` / `[pharma]` extra):** `export_gold_json_or_duckdb()` writes JSONL + `variables_schema.txt` universally and materializes `.duckdb` + `.parquet` automatically whenever `duckdb` is installed.

## Next Recommended Engineering Milestones

1. **FDA Complete Response Letter (CRL) & Multidisciplinary Review PDF Extractor:** Integrate optional `PyMuPDF` / `Docling` table and deficiency extraction into `fda.py` to classify Module 3 CMC vs. Module 5 clinical efficacy CRL deficiencies directly from published FDA review packages.
2. **PostgreSQL / pgvector Target Migration Runner:** Consume the generated `variables_schema.txt` and `warehouse_variables.txt` catalogs to emit automated PostgreSQL DDL + `COPY` bulk-load scripts for multi-user server deployments (`Milestone 3–4`).
3. **Full PyMC Hierarchical Shrinkage Backend (Optional `[pharma]` Extra):** Add MCMC posterior predictive checks alongside the built-in analytical Beta-Binomial engine for continuous multi-arm hierarchical borrowing.
