# Persistent Implementation Status Record (`v0.6.0`)

Maintained per Section 28 so future contributors and autonomous coding agents can resume or extend work without re-auditing the repository.

## Completed & Verified (`100%` Operational in `v0.6.0`)

- **Core Biodiversity & Chemistry Foundation (`v0.1.0–v0.5.0` Retained):**
  - `121` curated sources (`registry/sources.yaml`), `25` zero-auth executable connectors, `5` versioned `fbb fetch` recipes, `7` declarative domain packs (`registry/packs.yaml`), SSSOM crosswalk builder (`crosswalk.py`), FAIR exporters (`export.py`), `--commercial-safe` rights gate (`rights.py`), cryptographic bundle verifier (`verify.py`), and stdio MCP server (`mcp_server.py`).
- **Pharmaceutical Research Intelligence Platform (`src/fungis_bio_break/pharma/`):**
  - `models.py` — Bitemporal envelopes, microbial origin & BGC lineage models, PICOTS & numerical measurements, `S01–F12–U05` outcomes, 13D similarity, and 7D uncollapsed Bayesian schemas (`17` exported Draft 2020-12 JSON Schemas in `schemas/`).
  - `warehouse.py` — 38-table SQLite/FTS5 Silver & Gold bitemporal warehouse with SHA-256-checked SQL migrations, `get_trials_as_of()`, `audit_temporal_leakage()`, immutable forecast/override ledgers, and JSONL + optional DuckDB/Parquet Gold exports.
  - `ai_runtime.py` & `registry/models.yaml` — `32` revision-pinned Hugging Face models (`20` bio + `12` medical), hardware probe, proprietary cloud host blocker, memory budget guards, sequential load/unload, and pretraining memorization flags.
  - `resolution.py` & `registry/pharma_benchmark.yaml` — Deterministic-first drug resolution (`InChIKey` / `RxCUI` / `ChEMBL` / `NDA-BLA` -> alias/code/brand -> fuzzy review queue), formulation separation, `NCT` study-family deduplication, and 13-program fungal/bacterial benchmark catalog.
  - `roles.py` — All 19 multidisciplinary specialist role contracts and non-majority-vote disagreement persistence.
  - `retrieval.py` — Dated Knowledge Graph traversal, FTS5 BM25 + dense biomedical vector + KG Reciprocal Rank Fusion (RRF), study deduplication, and `Recall@K` / `MRR` / `nDCG@K` evaluator.
  - `extraction.py` & `verification.py` — PICOTS + unit/denominator numerical extractor, 6-gate claim verifier, prompt-injection sanitizer, and independent adversarial challenger.
  - `fda.py` & `registry/fda_framework.yaml` — eCTD Modules 1–5, 6 FDA forms, 9 ICH/FDA guidances, CDER vs. CBER routing, and efficacy-decoupled completeness scoring.
  - `outcomes.py`, `similarity.py`, `stats.py`, `bayesian.py`, `evaluation.py`, `reviews.py`, `workflow.py`, `dashboard.py` — Full quantitative, regulatory, forecasting, 22-step continuous-improvement, and 6-view interactive HTML explorer stack.

## Partially Implemented / Optional Extensions

- **In-Process Weight Execution (`[local-ai]` extra):** `SequentialModelManager` executes `transformers` weights locally when cached on disk or connects to a local `vLLM` / `llama.cpp` server, and falls back seamlessly to deterministic projections/rules when ML weights are not installed.
- **DuckDB/Parquet Warehouse Mirror (`[analytics]` / `[pharma]` extra):** `export_gold_json_or_duckdb()` writes JSONL universally and materializes `.duckdb` + `.parquet` automatically whenever `duckdb` is installed.

## Next Recommended Engineering Milestones

1. **PubMed `efetch` XML Abstract & `ClinicalTrials.gov` `resultsSection.outcomeMeasuresModule` Deep Parser:** Extract arm-level p-values and primary-endpoint failure statements directly from posted results tables to elevate Milestone 1→2 sensitivity on completed-but-failed trials (`Surotomycin`).
2. **AACT Monthly Snapshot Bulk Loader (`fbb fetch` + `PharmaWarehouse`):** Stream dated CTTI AACT pipe-delimited snapshots to scale from Milestone 1 (`100` microbial programs) to Milestone 2–3 (`1,000–10,000` historically versioned investigations).
3. **Full PyMC Hierarchical Shrinkage Backend (Optional `[pharma]` Extra):** Add MCMC posterior predictive checks alongside the built-in analytical Beta-Binomial engine for continuous multi-arm hierarchical borrowing.
