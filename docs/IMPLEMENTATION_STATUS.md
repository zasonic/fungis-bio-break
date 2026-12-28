# Persistent Implementation Status Record (`v0.8.0`)

Maintained per Section 28 so future contributors and autonomous coding agents can resume or extend work without re-auditing the repository.

## Completed & Verified (`100%` Operational in `v0.8.0`)

- **Core Biodiversity & Chemistry Foundation (`v0.1.0–v0.5.0` Retained):**
  - `121` curated sources (`registry/sources.yaml`), `26` zero-auth executable connectors, `7` versioned `fbb fetch` recipes, `7` declarative domain packs (`registry/packs.yaml`), SSSOM crosswalk builder (`crosswalk.py`), FAIR exporters (`export.py`), `--commercial-safe` rights gate (`rights.py`), cryptographic bundle verifier (`verify.py`), and stdio MCP server (`mcp_server.py`).
- **Zero-Hardcode RSS/Atom & REST Incremental Delta Crawler (`registry/feeds.yaml`, `src/fungis_bio_break/feeds.py`):**
  - `11` verified zero-auth feeds (`ClinicalTrials.gov` RSS + API v2 delta, `DailyMed` SPL RSS, `FDA` Drugs/Recalls/MedWatch/Press RSS, `openFDA` CRL delta API, and `Europe PMC` articles + preprints `FIRST_PDATE` delta).
  - Supports arbitrary ad-hoc `--url` RSS 2.0 / Atom 1.0 feeds and dynamic `--topic` / `--since` queries, persistent HTTP `ETag` (`304 Not Modified`), `Last-Modified`, cursor pagination, and `seen_ids` checkpoints, `RunStore` SHA-256 capture, companion `variables_schema.txt`, optional direct `PharmaWarehouse` ingestion, CLI `fbb feeds list|show|crawl`, and MCP `feeds_list` / `crawl_feeds`.
- **Dynamic Live Pharmaceutical Entity Resolution (`pharma/resolution.py`, `workflow.py`):**
  - `PharmaceuticalEntityResolver.resolve_drug(..., resolve_live=True)` / `fbb pharma resolve --live` / MCP `pharma_resolve_drug(resolve_live=True)` dynamically resolves uncataloged drugs via live `RxNorm`, `ChEMBL`, `PubChem`, and `openFDA` lookups without hardcoded YAML entries. `workflow.py` enables `resolve_live=True` whenever `collect_live=True`.
- **FDA Complete Response Letters (`fda-crl-archive`) & Orange Book (`pharma/orange_book.py`):**
  - `connectors/fda_crl.py` queries `https://api.fda.gov/transparency/crl.json`, normalizes dates/application numbers, tags eCTD Module 3/4/5 deficiencies (`CMC_MANUFACTURING`, `CLINICAL_EFFICACY`, `CLINICAL_SAFETY`, `BIOSTATISTICS_DESIGN`, `NONCLINICAL_TOXICOLOGY`), persists to `regulatory_documents`, `regulatory_reviews`, and `regulatory_deficiencies`, and drives `F09`/`F08`/`F01`/`F02`/`F06`.
  - Fixed `openfda.py` Lucene query encoding (` OR ` instead of literal `+` -> `%2B` 404).
  - `pharma/orange_book.py` + `fda-orange-book-zip` recipe (`registry/recipes.yaml`) ingests tilde-delimited (`~`) `products.txt`, `patent.txt`, and `exclusivity.txt` archives (`fbb pharma import-orange-book` / MCP `pharma_import_orange_book`) with `"Approved Prior to Jan 1, 1982"` date parsing, bitemporal cutoffs, and dual `.txt` variable manifests.
- **Automated Database Migration & Consolidation Compiler (`src/fungis_bio_break/migrate.py`):**
  - `fbb migrate <targets...> --output-dir PATH [--dialect {all,postgres,duckdb,sqlite}]` and MCP `compile_database_migration` merge pulled `RunStore` bundles and SQLite `PharmaWarehouse` files into `consolidated.sqlite` (38 warehouse tables + `assertion_records` + `taxon_assertions`, `PRAGMA foreign_key_check == 0`), topological RFC-4180 `tables/*.csv`, `postgres_pgvector_schema.sql` (`pgvector` HNSW + `pg_trgm`), `postgres_copy_load.sql`, optional `consolidated.duckdb`/Parquet, `variables_schema.txt`, and `migration_manifest.json`.
- **Deep Clinical Results, NI Margin Math, & Universal `.txt` Variable Manifests (`v0.7.0–v0.8.0`):**
  - `outcomes.py` evaluates non-inferiority 95% CI lower bounds directly against parsed `%` margins (verified live on `Surotomycin`: `S01, F01, F06, F10, U03`), unhyphenated `"noninferiority"` phrases, and discordant pivotal trial replication.
  - `20` Draft 2020-12 JSON Schemas exported in `schemas/` (`feed-spec`, `feed-crawl-report`, and `migration-bundle-manifest` added).
- **Repo-Wide Zero-Mock / Zero-Dummy Data Enforcement:**
  - `tests/test_v08_feeds_migrate_fda_zeromock.py::test_zero_mock_or_dummy_identifiers_across_entire_repo` scans `src/`, `registry/`, `scripts/`, and `tests/` for forbidden placeholder tokens and enforces authentic primary-source identifiers across the entire repository.

## Partially Implemented / Optional Extensions

- **In-Process Weight Execution (`[local-ai]` extra):** `SequentialModelManager` executes `transformers` weights locally when cached on disk or connects to a local `vLLM` / `llama.cpp` server, and falls back seamlessly to deterministic projections/rules when ML weights are not installed.
- **DuckDB/Parquet Warehouse Mirror (`[analytics]` / `[pharma]` extra):** `migrate.py` and `export_gold_json_or_duckdb()` emit JSONL/CSV/SQLite/PostgreSQL universally and materialize `.duckdb` + `.parquet` automatically whenever `duckdb` is installed.

## Next Recommended Engineering Milestones

1. **Automated Scheduled Feed Ingestion Runner:** Wire `fbb feeds crawl --all` into a scheduled workflow artifact or self-hosted worker populating a rolling consolidated warehouse via `fbb migrate`.
2. **Optional `PyMuPDF` / `Docling` FDA Review PDF Parser:** Extract embedded tables from downloaded FDA multidisciplinary review PDFs when structured `openFDA` CRL text omits tabular appendices.
3. **Full `PyMC` Hierarchical Shrinkage Backend (Optional `[pharma]` Extra):** Add MCMC posterior predictive checks alongside the built-in analytical Beta-Binomial engine for Milestone 2–3 cohorts (>1,000 trials).
