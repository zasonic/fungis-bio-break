# Evidence-gated roadmap

This roadmap uses capability waves rather than calendar commitments. Each wave has an exit gate; incomplete or failed gates remain visible instead of being described as finished.

## Wave 1 — federated discovery slice

**Deliverables:** source atlas, seven executable connectors, normalized assertions, raw-response capture, checksums, per-source statuses, offline tests, and small live smoke tests.

**Exit gate:** clean package build; registry/connector consistency; offline suite passes; live failures are reported explicitly; no silent taxonomy or biological-association merging.

## Wave 2 — versioned fungal downloads

**Candidates:** UNITE release files, GlobalFungi, FungalTraits/FunFun, Catalogue of Life/ChecklistBank exports, Ensembl Fungi, FungiDB where access permits, and other resources whose upstream terms allow automated retrieval.

**Deliverables:** declarative download recipes, byte ceilings, checksums, release DOI/version capture, immutable raw files, normalized sample/source sheets, and resumable runs.

**Go/no-go gate:** official stable download location and redistribution terms are verified. Do not scrape interactive sites or bypass registration.

## Wave 3 — explicit taxonomy crosswalks

**Deliverables:** versioned source-pair crosswalk tables, exact/broader/narrower/related relationship types, conflict reports, and reviewer decisions.

**Exit gate:** known synonym, homonym, rank, and one-to-many fixtures pass; no match is promoted to equivalence from name strings alone.

## Wave 4 — analysis-ready local views

**Deliverables:** validated Frictionless descriptors, optional DuckDB/Parquet views, reproducible filtering, and dataset-level citation reports.

**Exit gate:** record counts and identifiers reconcile with JSONL; export validation passes; derived tables retain provenance keys.

## Wave 5 — domain packs

**Candidates:** ecology/eDNA, genomics/proteins, enzymes/metabolites, culture collections, pathogen–host interactions, and citizen-science observations/images.

**Exit gate per pack:** a domain reviewer approves source coverage, limitations, test fixtures, and rights metadata; an optional source cannot block the core release.

## Explicitly out of scope until justified

A replacement taxonomy, a monolithic copied data lake, unversioned web scraping, a dashboard without a demonstrated user workflow, and AI-generated biological links treated as evidence.
