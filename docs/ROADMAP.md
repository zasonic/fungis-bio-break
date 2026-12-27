# Evidence-gated roadmap

This roadmap uses capability waves rather than calendar commitments. Each wave has an exit gate; incomplete or failed gates remain visible instead of being described as finished.

## Wave 1 — federated discovery slice

**Deliverables:** source atlas, seven executable connectors, normalized assertions, raw-response capture, checksums, per-source statuses, offline tests, and small live smoke tests.

**Exit gate:** clean package build; registry/connector consistency; offline suite passes; live failures are reported explicitly; no silent taxonomy or biological-association merging.

## Wave 1b — bacterial and yeast expansion (delivered in v0.2.0)

**Deliverables:** explicit organism-routing tags, a yeast source filter, kingdom-selectable GBIF queries with Fungi as the default, a paginated BacDive REST v2 connector, and specialist bacterial/archaeal and yeast atlas entries.

**Exit gate:** bacterial and yeast live queries produce schema-valid records; BacDive preserves full nested records and domain labels; pagination or missing-ID shortfalls set `complete=false`; all offline tests and registry/connector checks pass. This wave does not claim enumeration of every organism or every upstream record.

## Wave 2 — versioned fungal and microbial downloads (initial engine delivered in v0.3.0)

**Candidates:** UNITE release files, GlobalFungi, FungalTraits/FunFun, Catalogue of Life/ChecklistBank exports, FYPO, FungalRoot, Madin et al. traits, StrainDiscoveryDatabase, FungAMR, and other resources whose upstream terms allow automated retrieval.

**Deliverables:** declarative download recipes (`registry/recipes.yaml`), `fbb fetch` CLI with byte ceilings, SHA-256 checksums, release DOI/version capture, license verification gate, immutable raw files, and HTTP `Range` resumable runs.

**Go/no-go gate:** official stable download location and redistribution terms are verified. Do not scrape interactive sites or bypass registration.

## Wave 3 — explicit taxonomy crosswalks (initial engine delivered in v0.3.0)

**Deliverables:** `fbb crosswalk build` & `validate`, versioned source-pair SSSOM TSV crosswalk tables, exact/broader/narrower/related relationship types, automated conflict reports, and reviewer status fields.

**Exit gate:** known synonym, homonym, rank, and one-to-many fixtures pass; no match is promoted to `skos:exactMatch` from name strings alone.

## Wave 4 — analysis-ready local views (delivered in v0.3.0)

**Deliverables:** `fbb export` (`tabular`, `frictionless` `datapackage.json`, `rocrate` 1.1 `ro-crate-metadata.json`, optional `duckdb`/Parquet views), `fbb cite` dataset-level citation and rights reports (Markdown, BibTeX, CSL-JSON), and `fbb mcp` stdio Model Context Protocol server.

**Exit gate:** record counts and identifiers reconcile with JSONL; export validation passes; derived tables retain provenance keys.

## Wave 5 — domain packs

**Candidates:** ecology/eDNA, genomics/proteins, enzymes/metabolites, fungal/bacterial AMR, culture collections, pathogen–host interactions, and citizen-science observations/images.

**Exit gate per pack:** a domain reviewer approves source coverage, limitations, test fixtures, and rights metadata; an optional source cannot block the core release.

## Explicitly out of scope until justified

A replacement taxonomy, a monolithic copied data lake, unversioned web scraping, a dashboard without a demonstrated user workflow, and AI-generated biological links treated as evidence.
