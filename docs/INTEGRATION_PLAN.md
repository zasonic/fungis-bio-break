# Integration Plan & Dependency-Aware Architecture

## Guiding Integration Principles

1. **Extend Rather Than Replace:** Retain `AssertionRecord`, `Provenance`, `RunStore`, `BaseConnector`, SSSOM `crosswalk.py`, `rights.py`, `verify.py`, and `mcp_server.py` intact while layering pharmaceutical research intelligence inside `src/fungis_bio_break/pharma/`.
2. **Zero Core Dependency Bloat:** Core `pip install .` continues requiring only `httpx`, `pydantic`, and `PyYAML` (plus Python 3.11+ `sqlite3` 3.45+ with FTS5 and exact analytical math functions), guaranteeing fast container builds and zero skipped tests in CI. Optional scientific/ML extras (`pip install '.[pharma]'` and `pip install '.[local-ai]'`) unlock `DuckDB`/`Parquet`, `RapidFuzz`, `SciPy`/`Statsmodels`/`Lifelines`, and in-process Hugging Face `transformers` weights.
3. **Microbial Strain-to-NDA Continuity:** Connect fungal and bacterial producer organisms (`GBIF`, `NCBI Taxonomy`, `ChecklistBank`), culture-collection strains (`StrainInfo`, `BacDive`), fermentation media (`MediaDive`), biosynthetic gene clusters (`MIBiG`), and resistance catalogs (`FungAMR`, `CARD`) directly to clinical trials and FDA eCTD Module 3 (CMC) and Module 5 (Clinical) evidence.

## Implemented Phase Sequence (Phases 0–10)

| Phase | Module(s) | Status | Verification Gate |
|---|---|---|---|
| **Phase 0: Repository Audit** | `docs/EXISTING_SYSTEM_AUDIT.md` | Completed | 76 baseline tests green; 10-column compatibility matrix verified |
| **Phase 1: Integration Foundation** | `pharma/models.py`, `pharma/warehouse.py`, `models_hub.py`, `pharma/ai_runtime.py` | Completed | 38-table idempotent SQL migrations; 32 pinned HF models; proprietary AI host blocker |
| **Phase 2: Research Data Engineering** | `connectors/{clinicaltrials_gov,openfda,dailymed,rxnorm,pubmed,crossref}.py`, `pharma/resolution.py` | Completed | 25 executable connectors; deterministic `InChIKey`/`RxCUI`/`ChEMBL` -> alias -> fuzzy queue; `audit_temporal_leakage()` |
| **Phase 3: Medical Retrieval** | `pharma/retrieval.py` | Completed | Dated Knowledge Graph + FTS5 BM25 + dense biomedical vector RRF + `NCT` study-family deduplication |
| **Phase 4: Independent Medical Agents** | `pharma/roles.py`, `pharma/ai_runtime.py` | Completed | 19 versioned specialist role contracts; non-majority-vote disagreement persistence; sequential model load/unload |
| **Phase 5: Evidence Verification** | `pharma/extraction.py`, `pharma/verification.py` | Completed | PICOTS + unit/denominator arithmetic checks; Crossref/PubMed retraction checks; prompt-injection sanitizer; adversarial challenger |
| **Phase 6: Historical Outcome Intelligence** | `pharma/outcomes.py`, `pharma/fda.py`, `pharma/similarity.py`, `registry/fda_framework.yaml` | Completed | `S01–S05` / `F01–F12` / `U01–U05` classifier (`0` missing-as-failure); eCTD Modules 1–5 & 9 ICH/FDA guidances; 13D similarity |
| **Phase 7: Statistical & Bayesian Confidence** | `pharma/stats.py`, `pharma/bayesian.py`, `pharma/evaluation.py`, `pharma/reviews.py` | Completed | Deterministic frequentist/DerSimonian-Laird meta-analysis; 7 uncollapsed Bayesian posteriors + 7 sensitivity scenarios; grouped/temporal holdout Brier/BSS/ECE; immutable human overrides |
| **Phase 8: User Experience** | `pharma/dashboard.py`, `cli.py`, `mcp_server.py` | Completed | Self-contained 6-view interactive HTML evidence explorer (`fbb pharma dashboard`), CLI `fbb pharma`, and 4 MCP tools |
| **Phase 9: Validation & Benchmarks** | `tests/test_v06_pharma_intelligence.py`, `registry/pharma_benchmark.yaml` | Completed | Full unit/integration/regression suite (`83` passed, `81.19%` branch coverage) + live 13-program fungal/bacterial benchmark |
| **Phase 10: Continuous Improvement** | `pharma/workflow.py` | Completed | Bounded 22-step lifecycle (`run_research_lifecycle`), snapshot-hash convergence stop, and `reconcile_prediction_outcome()` |

## Recovery, Data Update, & Model Replacement Procedures

- **Interrupted Workflow & Warehouse Recovery:** `PharmaWarehouse` runs SQLite in `WAL` (Write-Ahead Logging) mode with atomic transactions per migration and per ingestion batch; Bronze `RunStore` directories are immutable, and `fbb fetch run` resumes interrupted downloads via HTTP `Range` + SHA-256 verification.
- **Incremental Data Updates:** Re-run `fbb pharma investigate "<drug>" --warehouse runs/pharma/warehouse.sqlite` to append new Bronze snapshots and update Silver `trial_versions` without overwriting prior `prediction_records` or `expert_assessments`.
- **Model Replacement Without Rebuilding Evidence:** Edit or append a 40-char commit SHA in `registry/models.yaml` (verified via `fbb models inspect <owner>/<repo> --latest`) and re-run `SequentialModelManager.register_in_warehouse()`; Bronze and Silver evidence tables carry zero hard dependency on model embeddings or weights.
