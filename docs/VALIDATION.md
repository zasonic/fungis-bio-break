# Validation record

Reviewed on **2026-12-25** for version **0.1.0**. This file records checks actually performed; it is not a claim of permanent upstream compatibility or complete biological coverage.

## Offline quality gates

- **25 tests passed** using mocked HTTP transport; no live service is required for the unit suite.
- **Ruff passed** for `src`, `tests`, and `scripts`.
- **Source registry passed:** 57 unique resources and 7 declared executable connectors; registry and connector declarations agree.
- **Wheel and source distribution built successfully.** The installed wheel loaded all 57 registry entries and passed `fbb sources validate`.
- **Generated schemas passed independent JSON Schema 2020-12 validation.** Four live manifests and eight live normalized records were also validated against the exported schemas.
- **Credential-redaction tests passed** for API keys, tokens, email, and mailto fields in persisted URLs/query metadata.
- **Content-addressing tests passed:** identical bytes share one raw file even across different operations, while separate retrieval events remain recorded.
- **Container write check is defined in `automation/ci.yml`.** A Docker daemon was unavailable in the local build environment, so the container build and unprivileged write test are not claimed as locally executed.

## Live smoke checks

Queries were intentionally bounded to one normalized record per applicable source. `Pleurotus ostreatus` was used for taxon-oriented checks; the AlphaFold check used the fungal UniProt accession `A0A2Z6ERK9` returned by the live UniProt query.

| Run | Source | Observed result | Run ID |
|---|---|---|---|
| Resolve | GBIF | `success`, one checklist-scoped v2 candidate | `20261225T080142Z-a68aa0f5` |
| Resolve | NCBI Taxonomy | `success`, one native taxon record | `20261225T080142Z-a68aa0f5` |
| Collect | GBIF | `success`, one occurrence normalized | `20261225T080144Z-faec9590` |
| Collect | UniProtKB | `success`, one protein normalized | `20261225T080144Z-faec9590` |
| Collect | Europe PMC | `success`, one literature record normalized | `20261225T080144Z-faec9590` |
| Collect | RCSB PDB | `success`, one structure-entry identifier normalized | `20261225T080144Z-faec9590` |
| Compound | PubChem | `success`, one compound normalized | `20261225T080149Z-3adc20df` |
| AlphaFold | AlphaFold DB | `success`, current model schema normalized | `20261225T080150Z-cb1aa05f` |

The live run directories are excluded from source control because upstream records can carry distinct reuse terms and dynamic content. When activated from `automation/live-smoke.yml`, the scheduled smoke workflow creates fresh evidence artifacts instead of treating these historical run IDs as immutable upstream releases.

## Deliberately not established

- Exhaustive recall, representative sampling, biological correctness of upstream records, or independent corroboration.
- Long-term API availability, performance at scale, or compatibility with every taxon/compound/accession.
- Taxonomic equivalence between GBIF, NCBI, COL, MycoBank, Species Fungorum, UNITE, or any other source.
- Rights to redistribute raw live responses; every source and release still requires appropriate attribution and rights review.
- Production readiness of registry-only or download-only routes.
- Experimental verification of protein structures, compounds, enzyme activities, traits, or literature claims.

## Release gate

A future release should repeat the offline suite, build/install check, independent schema validation, and small live checks after connector changes. API migrations, changed terms, credential leakage, a registry/connector mismatch, or conversion of failed requests into apparent biological absence are stop conditions.
