# Data Dictionary — 38-Entity Bitemporal Pharmaceutical Warehouse

`PharmaWarehouse` (`src/fungis_bio_break/pharma/warehouse.py`) manages **38 relational tables** (all 36 Section 8 logical entities plus `microbial_origins` and `biosynthetic_lineages`) and one FTS5 virtual index (`evidence_fts`), versioned via SHA-256-checked SQL migrations (`schema_migrations`).

## Principal Analytical Grain

Every quantitative observation and forecast resolves along the five-axis analytical key:
`(drug_id, indication_id, clinical_trial_id, endpoint_id, observation_or_cutoff_date)`.
A pharmaceutical never carries a single universal success flag; indication-specific outcomes (e.g., `daptomycin` approved in bacteremia vs. failed in pneumonia) remain separate.

## Bitemporal & Provenance Columns

- `event_date`: Date the biological/clinical event occurred (e.g., trial `start_date`).
- `public_date`: Date the versioned record first became publicly accessible (`studyFirstPostDate`, `resultsFirstPostDate`, `pub_date`, or `submission_status_date`). Partial `YYYY` or `YYYY-MM` dates parse conservatively to year-end or month-end (`parse_flexible_date`) to prevent intra-period forward leakage.
- `ingestion_date`: ISO-8601 UTC timestamp when `RunStore` captured the raw HTTP bytes.
- `valid_from` / `valid_to`: Bitemporal interval during which a specific `trial_versions` or `drug_aliases` snapshot represented the active public state (`NULL` = currently active).
- `raw_sha256` / `raw_path`: Content-addressed Bronze digest verified by `fbb verify`.

## Table Catalog (38 Tables)

| Domain Group | Tables | Primary Keys & Key Foreign Relationships |
|---|---|---|
| **Pharmaceutical & Microbial Identity (6)** | `drugs`, `drug_aliases`, `microbial_origins`, `biosynthetic_lineages`, `therapeutic_areas`, `indications`, `biological_targets`, `organizations` | `drugs.drug_id` (`rxcui`, `chembl_id`, `inchikey`, `distinct_formulations_json`); `microbial_origins` links `drug_id` to `organism_group`, `modality`, `ncbi_taxon_id`, `strain_identifier`, `bacdive_id`, `mediadive_medium_id`; `biosynthetic_lineages` links `mibig_bgc_id`, `chebi_id`, `target_uniprot_id`, `resistance_catalog_ref` |
| **Clinical Trials & Observations (6)** | `clinical_trials`, `trial_versions`, `trial_arms`, `trial_endpoints`, `clinical_observations`, `patient_population_summaries` | `clinical_trials.clinical_trial_id` (`nct_id`, `drug_id`, `indication_id`, `sponsor_organization_id`); `trial_versions` tracks `initial_registration` vs `latest_update` bitemporal intervals; `clinical_observations` stores original & unit-normalized values, `events`, `denominator`, CIs, and `origin_kind` |
| **Publications & FDA Regulatory (5)** | `publications`, `regulatory_documents`, `regulatory_reviews`, `regulatory_deficiencies`, `approval_decisions` | `publications` tracks `pmid`, `pmcid`, `doi`, `clinical_trial_id` (for study-family deduplication), and `is_retracted`; `regulatory_documents` & `regulatory_deficiencies` track `application_number`, `ectd_module` (`1–5`), and `regulatory_center` (`CDER` / `CBER`) |
| **Evidence Graph, Claims, & Verification (5)** | `evidence_sources`, `evidence_claims`, `evidence_relationships`, `evidence_verifications`, `conflicting_evidence` | `evidence_relationships` forms the dated Knowledge Graph; `evidence_verifications` stores `VERIFIED`..`RETRACTED` audits; `conflicting_evidence` persists inter-role disagreements and adversarial challenger findings |
| **Outcomes & Similarity (3)** | `failure_reasons`, `outcome_classifications`, `study_similarity_scores` | `outcome_classifications` stores multi-label `S01–S05` / `F01–F12` / `U01–U05` JSON arrays and `failure_scope`; `study_similarity_scores` stores 13-dimension vectors and `borrowing_justified` |
| **Sessions, Forecasts, Models, & Audit (11)** | `research_questions`, `research_sessions`, `research_reports`, `prediction_records`, `expert_assessments`, `model_registry`, `model_versions`, `validation_results`, `confidence_history`, `data_quality_findings`, `audit_events` | `prediction_records` and `expert_assessments` are append-only immutable ledgers (only `observed_outcome` / `observed_date` may be reconciled post-hoc) |

## Companion `.txt` Variable & Column Migration Manifests (`schema_manifest.py`)

Every database pull, dataset download, domain pack, FAIR/DuckDB export, AACT snapshot import, and `PharmaWarehouse` materialization automatically writes a companion `.txt` schema catalog (`variables_schema.txt` inside bundle directories, or `<db_stem>_variables.txt` alongside `.sqlite` databases):

- **Pipe-aligned machine- and human-readable columns:** `ordinal | variable_or_column | data_type | nullable_or_coverage | key_or_constraint | upstream_source | consolidation_target`.
- **Deep JSON, XML, & Delimited Snapshot unpacking:** recursively catalogs nested `records.jsonl -> attributes.*` paths, Bronze `raw/<source>/*.json` & `*.xml` fields, `.zip` archive table columns (including CTTI AACT pipe-delimited `|` and FDA Orange Book tilde-delimited `~` snapshots), and SQLite `*_json` payload subfields.
- **Cross-database consolidation:** `fbb variables <targets...> --output consolidated_variables_schema.txt` (or MCP `export_variables_txt`) merges multiple pulled databases and warehouses into a single master migration manifest.

## Automated Database Migration & Consolidation Target (`src/fungis_bio_break/migrate.py`)

`fbb migrate <targets...> --output-dir <DIR> [--dialect {all,postgres,duckdb,sqlite}] [--embedding-dim 768]` (and MCP `compile_database_migration`) consolidates heterogeneous `RunStore` bundles (`records.jsonl`), domain packs, and SQLite `PharmaWarehouse` files into:

- `consolidated.sqlite` — All `38` warehouse tables plus universal `assertion_records` and `taxon_assertions` tables (`PRAGMA foreign_key_check == 0`).
- `tables/<table_name>.csv` — Topological FK-ordered RFC-4180 CSV exports.
- `postgres_pgvector_schema.sql` & `postgres_copy_load.sql` — Idempotent PostgreSQL 16+ DDL (`pgvector` HNSW `evidence_embeddings`, `pg_trgm` `drug_aliases`, `JSONB` columns) and ordered `\copy` bulk-load script.
- `consolidated.duckdb` & `parquet/<table_name>.parquet` — Materialized automatically when `duckdb` is installed.
- `variables_schema.txt` & `migration_manifest.json` (validated against `schemas/migration-bundle-manifest.schema.json`).

