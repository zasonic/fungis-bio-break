# Clinical Evidence Extraction, Verification, & Adversarial Challenge Framework

## 1. Structured PICOTS & Numerical Extraction (`pharma/extraction.py`)

`extract_picots_from_records()` extracts structured clinical trial profiles without inventing unreported fields:
- **PICOTS Core:** `population` (conditions, eligible sex, minimum/maximum age), `intervention` (experimental arm labels, doses, strain potencies), `comparator` (active, placebo, or explicit single-arm annotation), `outcome` (prespecified primary endpoints), `time` (observation horizons), and `setting` (study type and lead sponsor).
- **Methodological Attributes:** `trial_phase`, `enrollment_count`, `enrollment_type` (`ACTUAL` vs `ESTIMATED`), `randomization`, `blinding`, `study_design`, `secondary_endpoints`, `analysis_population`, `limitations`, and `independent_replication`.
- **Deterministic Numerical & Unit Validation:** `extract_measurements_from_text()` and `normalize_unit()` convert `g -> mg`, `mg/L` & `mcg/mL -> ug/mL`, and `% -> proportion`, retaining exact character offsets (`source_location`), `original_value`, `original_unit`, `events`, and `denominator`. Reported percentages contradicting `events / denominator` by `> 0.6` percentage points are automatically marked `CONTRADICTED`.

## 2. Independent Claim Verification (`pharma/verification.py`)

Every `EvidenceClaim` is audited independently across six gates before receiving one of the seven required statuses (`VERIFIED`, `PARTIALLY SUPPORTED`, `CONTRADICTED`, `INSUFFICIENT EVIDENCE`, `REQUIRES HUMAN REVIEW`, `OUTDATED`, `RETRACTED`):
1. **Primary Citation Gate:** Statements citing only another agent or role (`agent:*`, `role:*`) fail closed to `INSUFFICIENT EVIDENCE`.
2. **Cryptographic Provenance Gate:** Verifies `Provenance.raw_sha256` presence (`PARTIALLY SUPPORTED` if missing).
3. **Retraction Gate:** Cross-checks PubMed `pubtype` and Crossref `update-to` / `relation` metadata (`RETRACTED` if flagged).
4. **Temporal Cutoff Gate:** Verifies `public_date <= prediction_cutoff` (`OUTDATED` if leaked).
5. **Deterministic Arithmetic Gate:** Audits `0 <= events <= denominator`, proportion arithmetic, and `ci_lower <= ci_upper`.
6. **NLI Contradiction Screen:** Evaluates claim text against sanitized corpus passages using `deberta-clinicaltrials-nli` / lexical negation rules.

## 3. Adversarial Challenger & Prompt-Injection Defense

- **Untrusted Input Sanitization:** `sanitize_untrusted_evidence_text()` neutralizes instruction-override strings (`ignore previous instructions`, `override verification`, etc.) in external abstracts/registries and emits a high-severity challenge flag.
- **Active Counter-Evidence Discovery:** `run_adversarial_challenger()` scans time-eligible records for FDA Module 3 CMC recalls (`manufacturing_or_cmc_recall`), Complete Response Letters (`regulatory_deficiency_or_crl`), surfactant/tissue exposure blocks (`exposure_or_surfactant_inhibition`), terminated/withdrawn trials (`contradictory_trial_result`), functional unblinding (`trial_design_or_unblinding_bias`), and multi-paper `NCT` overlap (`duplicate_study_population`).
- **Prohibition on Majority-Vote Erasure:** `reconcile_role_assertions()` (`pharma/roles.py`) guarantees that primary-source counter-evidence from a single specialist role is persisted in `conflicting_evidence` and escalated to `REQUIRES HUMAN REVIEW` rather than outvoted.
