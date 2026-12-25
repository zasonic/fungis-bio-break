# Validation record

Reviewed on **2026-12-25** for version **0.2.0**. This file records checks actually performed; it is not a claim of permanent upstream compatibility, complete organism coverage, or unrestricted data redistribution.

## Offline quality gates

- **44 tests passed** using mocked HTTP transport; no live service is required for the unit suite.
- **Ruff passed** for `src`, `tests`, and `scripts`.
- **Source registry passed:** 75 unique resources and 8 declared executable connectors; registry and connector declarations agree.
- **Organism-routing tests passed:** bacteria and yeast filters include the expected specialist resources; Bacteria and Archaea remain separate groups; legacy `fungi_scope` input remains accepted while output uses `organism_scope`.
- **BacDive regression tests passed:** exact taxonomy paths, 100-ID pages, 100-record fetch batches, nested-record preservation, list-valued NCBI assertions, source-qualified accessions, sparse/empty records, count under/over-return, missing IDs, malformed responses, and incomplete runner status.
- **GBIF regression tests passed:** Fungi remains the default; realistic Bacteria and Archaea `DOMAIN` classifications are accepted; occurrence queries preserve the explicitly requested GBIF kingdom.
- **Wheel and source distribution built successfully.** The installed wheel reported version 0.2.0, loaded all 75 registry entries from its packaged YAML, and passed `sources validate`.
- **Generated schemas passed independent JSON Schema 2020-12 validation.** Five selected live manifests and 14 live normalized records were validated against the exported schemas; record totals and raw-file presence were also checked.
- **Credential-redaction tests passed** for API keys, tokens, email, and mailto fields in persisted URLs/query metadata.
- **Content-addressing tests passed:** identical bytes share one raw file even across different operations, while separate retrieval events remain recorded.
- **Container write check is defined in `automation/ci.yml`.** A Docker daemon was unavailable in the local build environment, so the container build and unprivileged write test are not claimed as locally executed.

## Live smoke checks

Queries were intentionally bounded to one normalized record per applicable source. The bacterial checks used *Escherichia coli*; the yeast checks used *Saccharomyces cerevisiae*.

| Run | Source(s) | Observed result | Run ID |
|---|---|---|---|
| Bacterial resolve | GBIF + NCBI Taxonomy | Both `success`; two native taxon candidates normalized | `20261225T161112Z-65ba21d7` |
| Bacterial collect | BacDive | `success`; one full nested strain record normalized from 1,988 reported matches; requested bounded operation complete, pagination not exhausted | `20261225T161311Z-3784264b` |
| Bacterial collect | GBIF + UniProtKB + Europe PMC + RCSB PDB | All `success`; one occurrence, protein, literature record, and structure entry normalized | `20261225T161311Z-3784264b` |
| Yeast resolve | GBIF + NCBI Taxonomy | Both `success`; two native taxon candidates normalized | `20261225T161328Z-b861f426` |
| Yeast collect | GBIF + UniProtKB + Europe PMC + RCSB PDB | All `success`; four bounded records normalized | `20261225T161334Z-75a5be0a` |
| Archaeal resolve | GBIF + NCBI Taxonomy | GBIF `success`; NCBI `empty` for the exact queried name, retained as a name-matching result rather than biological absence | `20261225T161127Z-60c1867f` |

The final BacDive record preserved its native domain, complete nested JSON, record DOI, culture-collection numbers, references, and source-qualified genome accessions. Its `General` section contained distinct strain- and species-level NCBI assertions; only the unambiguous species-level NCBI Taxonomy ID was copied into the normalized taxon assertion.

An earlier live check exposed GBIF's `DOMAIN=Bacteria` response where the initial implementation accepted only `KINGDOM`. The filter was corrected, realistic Bacteria and Archaea fixtures were added, and the successful runs above were repeated after the fix.

## New-source route checks

Official home/documentation routes for the 18 newly added resources were requested without bypassing access controls. Most returned HTTP 200. The initially registered LPSN `/api` path returned 404 and was corrected to the official `https://api.lpsn.dsmz.de/` service, whose documentation also establishes that API use requires registration. At final checking, BV-BRC's homepage returned 403 while its API documentation returned 200; CARD pages returned 500; VFDB's homepage had a connection error while its download documentation returned 200; JGI IMG/M returned 403 and was already marked provisional for reported maintenance. These are recorded availability observations, not evidence that a resource or organism is absent.

The live run directories are excluded from source control because upstream records can carry distinct reuse terms and dynamic content. When activated from `automation/live-smoke.yml`, the scheduled smoke workflow creates fresh fungal, bacterial, and yeast evidence artifacts instead of treating these historical run IDs as immutable upstream releases.

## Deliberately not established

- Enumeration of every bacterium, yeast, strain, or upstream record; exhaustive recall; representative sampling; or independent biological corroboration.
- Long-term API availability, performance at scale, or compatibility with every taxon/compound/accession.
- Taxonomic equivalence between GBIF, NCBI, GTDB, LPSN, COL, MycoBank, Species Fungorum, UNITE, or any other source.
- Rights to redistribute raw live responses or registry-linked bulk data; every source and release still requires appropriate attribution and rights review.
- Production readiness of registry-only or download-only routes, including provisional JGI IMG/M and unresolved JaponicusDB/eggNOG data terms.
- Experimental verification of interactions, orthology, regulatory associations, structures, compounds, enzyme activities, traits, or literature claims.

## Release gate

A future release should repeat the offline suite, build/install check, independent schema validation, and small live checks after connector changes. API migrations, changed terms, credential leakage, registry/connector mismatch, false `complete=true` states, conflation of Bacteria with Archaea, or conversion of failed requests into apparent biological absence are stop conditions.
