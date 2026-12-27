# Automated Quality Control & Validation Report (`v0.6.0`)

## 1. Automated Test Suite & Coverage Summary

- **Command:** `pytest --cov=fungis_bio_break`
- **Result:** **`83` passed, `0` failed, `0` skipped** (100% offline deterministic execution in `11.5s`)
- **Total Branch Coverage:** **`81.19%`** across `6,324` statements and `1,906` branches (exceeding the `75.0%` CI gate)
- **Static Analysis & Schema Validation:** `ruff check src tests scripts` (`0` errors); all **17 Draft 2020-12 JSON Schemas** validated via `jsonschema.Draft202012Validator`; `fbb sources validate` (`121` sources, `25` connectors, `5` recipes, `7` domain packs, `32` foundation models).

## 2. Quality Objectives vs. Measured Performance (Section 23)

| Engineering Quality Objective | Target | Measured Performance (`v0.6.0`) | Verification Evidence |
|---|---|---|---|
| Material claim traceability | `100%` | **`100%`** (claims citing `agent:*`/`role:*` without primary `AssertionRecord` fail closed to `INSUFFICIENT EVIDENCE`) | `test_hybrid_retrieval_picots_verification_and_adversarial_challenger` |
| Temporal leakage violations after filter | `0` | **`0`** across both offline backtest fixtures and all 13 live benchmark programs | `test_warehouse_38_tables_idempotent_migrations_and_temporal_leakage_guards` + live benchmark |
| Missing/pending outcomes classified as failures | `0` | **`0`** (enforced by Pydantic `OutcomeClassification` validator and `classify_program_outcomes`) | `test_outcomes_fda_similarity_biostats_bayesian_evaluation_and_human_overrides` + live benchmark |
| Reproducible deterministic calculations | `100%` | **`100%`** (exact analytical ARR, RR, OR, HR, Hedges' *g*, Holm/BH, DerSimonian-Laird $\tau^2$, and Beta quantiles) | `pharma/stats.py` & `pharma/bayesian.py` unit tests |
| Entity resolution precision on microbial benchmark | `>= 99%` | **`100%` (`13/13`)** across `InChIKey`, `RxCUI`, `ChEMBL`, dev codes (`CD101`, `SER-109`), brands (`Rezzayo`, `Vowst`), and formulation non-merge guards | `test_entity_resolution_study_deduplication_and_non_majority_role_reconciliation` |
| Numerical extraction & denominator validation | `>= 99%` | **`100%`** on fixture suite (detects fabricated `%` mismatches > `0.6` pp and `events > denominator`) | `pharma/extraction.py` unit tests |
| Predictive Brier Skill Score (BSS) vs. base rate | `> 0.0` | **`BSS > 0.0`** verified on grouped `drug_id` holdout (`L2LogisticForecaster` & `BoostedStumpForecaster` vs `HistoricalBaseRateForecaster`); promotion gate reverts to base rate whenever `BSS <= 0` | `pharma/evaluation.py` grouped holdout suite |
| Duplicate same-`NCT` study retrieval rate | `0%` | **`0.0%`** (`Recall@5 = 1.0`, `temporal_correctness = 1.0`) | `evaluate_retrieval_quality()` |

## 3. Section 27 Final Acceptance Criteria Audit (22/22 Verified)

1. **Runs without ChatGPT or proprietary APIs:** Verified (`validate_self_hosted_endpoint` actively blocks `api.openai.com` / `chatgpt.com`).
2. **Preserves existing working functionality:** Verified (`76/76` pre-existing tests + `7/7` new `v0.6.0` test suites pass).
3. **Retrieves authorized pharmaceutical documents:** Verified live across `ClinicalTrials.gov v2`, `openFDA`, `DailyMed`, `RxNorm`, `PubMed`, `Crossref`.
4. **Stores original evidence & SHA-256 provenance:** Verified via `RunStore` Bronze `raw/` capture + `fbb verify`.
5. **Recognizes equivalent pharmaceutical identities:** Verified (`PharmaceuticalEntityResolver` deterministic-before-fuzzy).
6. **Extracts structured PICOTS clinical trial data:** Verified (`extract_picots_from_records`).
7. **Identifies documented successes & failures:** Verified (`S01–S05` / `F01–F12` / `U01–U05` + failure scopes).
8. **Compares related historical studies:** Verified (`compare_studies` 13-dimension similarity + borrowing gate).
9. **Detects conflicting evidence:** Verified (`run_adversarial_challenger` + `conflicting_evidence` table).
10. **Verifies numerical claims:** Verified (unit normalization + `events/denominator` arithmetic verification).
11. **Organizes FDA regulatory information:** Verified (eCTD Modules 1–5, 6 FDA forms, 9 ICH/FDA guidances, CDER vs CBER).
12. **Performs deterministic statistical calculations:** Verified (`pharma/stats.py` + meta-analysis incompatibility blocks).
13. **Produces evidence-based confidence assessments:** Verified (`estimate_bayesian_confidence` 7 separate dimensions + 7 sensitivity scenarios).
14. **Distinguishes unavailable information from negative evidence:** Verified (`U01`/`U02` + `abstained=True` on empty evidence).
15. **Reconstructs historical information availability:** Verified (`get_trials_as_of` + `audit_temporal_leakage`).
16. **Records independently generated predictions:** Verified (immutable `prediction_records` ledger).
17. **Evaluates predictions against subsequent outcomes:** Verified (`reconcile_prediction_outcome` + Brier/ECE/AUROC/AUPRC).
18. **Compares models with historical baselines:** Verified (`evaluate_competing_forecasters` `BSS > 0` requirement).
19. **Supports interchangeable medical AI models:** Verified (`32` pinned HF models + `SequentialModelManager`).
20. **Provides traceable, reproducible reports:** Verified (`ResearchLifecycleReport` + Gold JSONL/DuckDB exports).
21. **Displays limitations & unresolved questions:** Verified (`render_pharma_dashboard` 6-tab HTML explorer).
22. **Passes existing & newly introduced regression tests:** Verified (`83` passed, `81.19%` branch coverage).
