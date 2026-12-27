# Architecture and design decisions

## Decision

Build a **federated assertion collector**, not another authoritative taxonomy or organism database. Existing resources already curate names, strains, sequences, genomes, occurrences, traits, and literature. Fungi's Bio Break connects those resources across fungi, yeasts, bacteria, and explicitly labelled archaeal records, preserves their evidence and disagreements, and makes small research queries reproducible.

## First-release flow

```text
scientific name or identifier
        │
        ▼
source registry + bounded connector
        │
        ├── exact upstream response bytes ──► raw/<source>/…json + SHA-256
        │
        └── selected normalized assertions ─► records.jsonl
                                             statuses.json
                                             manifest.json
```

Every source runs independently. A slow, failed, or empty source is recorded without blocking other adapters and is never translated into evidence of biological absence.

## What is normalized

The common envelope normalizes provenance and routing fields:

- `schema_version` makes the normalized contract explicit.
- `source` and `source_record_id` retain the upstream authority and native identifier.
- `record_id` is only a source-namespaced local key such as `uniprot:P12345`; it is **not** a new global identifier.
- `record_type` distinguishes taxa, occurrences, proteins, literature, compounds, and structures.
- `taxa` contains taxonomic assertions attached by that source. An empty list is intentional when a query does not prove an organism relationship.
- `attributes` retains selected source-specific content; the exact API response remains under `raw/`.
- `provenance` records request URL, query, retrieval time, raw path, SHA-256, connector version, and rights note.

## What is deliberately not normalized away

- Competing accepted names, synonymies, ranks, or identifier mappings.
- Differences between observation, specimen, sequence, prediction, and experiment.
- Entry-level PDB matches versus chain/entity-level organism assignments.
- Literature mentions versus demonstrated biological associations.
- Compound identity versus organism origin, production, or bioactivity.
- Bacterial versus archaeal domains, and strain-level observations versus species-level generalizations.
- Curated regulatory or interaction evidence versus predicted or orthology-inferred associations.
- Empty search results versus biological absence.

## Identity policy

No universal “master taxon ID” is invented. GBIF usage keys, NCBI Taxonomy IDs, UNITE Species Hypothesis DOIs, INSDC accessions, UniProt accessions, BacDive strain IDs and record DOIs, GTDB releases/species clusters, DOIs, PMIDs/PMCIDs, InChIKeys, PubChem CIDs, and PDB IDs remain distinct. A BacDive strain ID is not recast as a universal taxon ID. GBIF v2 keys are retained with their `checklistKey` because they are checklist-scoped and may be alphanumeric. Crosswalks must be explicit, source-attributed assertions with relationship types; string equality is not enough.

GBIF name matching is scoped to a declared kingdom: Fungi remains the backward-compatible default, while Bacteria and Archaea require explicit CLI selection. Kingdom filtering does not eliminate homonyms, synonym conflicts, outdated classifications, or mixed-species records. BacDive preserves the source's own `domain` value, so Archaea are never silently relabelled as Bacteria. GTDB genome-based taxonomy, LPSN nomenclature, NCBI Taxonomy, and GBIF checklist matches remain separate assertions. Review match confidence and provenance before joining. Curated mappings should use SSSOM with predicate, justification, author, confidence, mapping-set version, and license; `skos:exactMatch` is reserved for genuine equivalence and is never inferred transitively.

## Organism and evidence routing

`SourceSpec.organism_groups` is a routing field, separate from data modalities. It supports atlas filters for fungi, yeasts, bacteria, archaea, oomycetes, and viruses where reviewed; these tags are project-relevant coverage, not exhaustive statements about every taxon in a resource. `organism_scope` retains the prose scope, and the legacy `fungi_scope` input key remains a deprecated validation alias for compatibility. GBIF's `--gbif-kingdom` option is deliberately source-specific and is never represented as a filter on BacDive or other connectors.

Specialist evidence remains specialist evidence: FYPO is vocabulary rather than a phenotype assertion; BioGRID physical and genetic interactions remain distinct; IntAct expansion status must be retained; STRING and eggNOG predictions are not experimental interactions; YEASTRACT direct, indirect, motif-predicted, and orthology-inferred associations are not interchangeable. CARD/VFDB noncommercial terms and YEASTRACT+ custom substantial-copy terms are routing metadata, not permissions granted by this repository.

## Standards to reuse

| Concern | Reuse | Repository behavior |
|---|---|---|
| Occurrences and taxon fields | Darwin Core | Preserve GBIF/DwC field names where practical; do not invent replacements for full exports. |
| Environmental samples | MIxS and archive sample metadata | Route users to ENA/SRA/MGnify releases rather than defining a competing sample checklist. |
| Sequence accessions | INSDC accessions and versions | Retain accession.version and database origin; do not treat all versions as interchangeable. |
| Taxon checklists | Catalogue of Life / ChecklistBank and source-native formats | Use versioned checklist exports for serious reconciliation; the live resolver is a discovery aid only. |
| Provenance | W3C PROV concepts | Model sources, activities, retrieval times, and derivations explicitly in run manifests. |
| Packaging | RO-Crate | Planned export after the core JSONL contract is validated; do not claim RO-Crate compliance yet. |
| Curated mappings | SSSOM | Keep reviewed crosswalks separate from source assertions, with mapping justification and versions. |
| Versioned evidence integration | GloBI / Preston / Nomer precedents | Reuse content hashes, retrieval events, verbatim records, and candidate maps; do not copy first-match auto-replacement. |
| Citation | `CITATION.cff` plus source citations | Cite both this software and every upstream dataset/resource used. |

## Repository boundaries

### Included now

- Reviewed, machine-readable source atlas with explicit organism routing.
- Small bounded API queries with exact raw JSON capture, including bounded multi-page BacDive lookup/fetch batches.
- Common assertion envelope and machine-readable schemas.
- Per-source completion states, checksums, retrieval events, and run manifests.
- Credential-redacted request/query metadata; raw bytes are stored after HTTP content decoding.
- Offline tests using mocked transport; optional live smoke tests.

### Not claimed now

- Complete mirrors of upstream databases.
- Automatic taxonomy reconciliation or universal entity resolution.
- Bulk high-throughput sequence analysis.
- License clearance for downstream redistribution.
- Experimental validation, protein-design validation, or clinical inference.
- A hosted web application or workflow engine.

### Natural extensions

1. Versioned download adapters with byte limits, checksums, release DOIs, and immutable manifests.
2. ChecklistBank/Catalogue of Life reconciliation for explicit crosswalk assertions.
3. Frictionless validation and RO-Crate export using their reference implementations.
4. Optional DuckDB/Parquet views over JSONL for larger local result sets.
5. Snakemake or Nextflow handoff only when a real multi-step analysis justifies it.

## Failure and quality gates

A release should not pass if registry entries and executable connector declarations disagree, raw files lack hashes, connector failures are converted to empty biological results, detected pagination shortfalls are marked complete, Bacteria and Archaea are conflated, tests require live services, or a new adapter silently creates organism–compound or organism–literature relationships from search terms alone.

---

## Pharmaceutical Research Intelligence Extension (`v0.6.0`)

`v0.6.0` extends the federated assertion collector into an independent, self-hosted **Fungal & Bacterial Pharmaceutical Research Intelligence Platform** (`src/fungis_bio_break/pharma/`) without requiring ChatGPT, OpenAI APIs, or proprietary cloud inference services.

### Strain-to-NDA Three-Layer Data Architecture

1. **Bronze Layer (`RunStore` + `fetch.py`):** Append-only, content-addressed `raw/` JSON/XML/file payloads with SHA-256 checksums, HTTP response headers, acquisition timestamps, and license provenance across **25 zero-auth live/lookup connectors** (`19` biological/chemical + `clinicaltrials-gov`, `openfda`, `dailymed`, `rxnorm`, `pubmed`, `crossref`).
2. **Silver Layer (`PharmaWarehouse`, 38 Relational Tables + FTS5):** Normalized, unit-standardized (`mg`, `ug/mL`, `proportion`), bitemporal relational entities (`event_date`, `public_date`, `ingestion_date`, `valid_from`, `valid_to`, `source_version`) bridging fungal/bacterial producers and strain consortia (`microbial_origins`, `biosynthetic_lineages`) to canonical `drugs`, `clinical_trials`, `trial_versions`, `publications`, and `regulatory_documents`.
3. **Gold Layer (`PharmaWarehouse` + JSONL / optional DuckDB & Parquet):** Point-in-time (`AS OF prediction_cutoff`) analytical tables for multidimensional `S01–S05` / `F01–F12` / `U01–U05` outcomes, 13-dimension study similarity matrices, FDA eCTD Module 1–5 documentation completeness, deterministic biostatistics, 7-dimension uncollapsed Bayesian posteriors, and competing forecaster calibration reports.

### Non-Negotiable Scientific & Epistemic Guards

- **Zero Proprietary Cloud Inference Lock-In:** `SequentialModelManager` (`pharma/ai_runtime.py`) actively blocks `api.openai.com`, `chatgpt.com`, `api.anthropic.com`, and proprietary endpoints, operating offline via deterministic math and local CPU encoders or self-hosted `vLLM` / `llama.cpp` servers.
- **Zero Temporal Leakage:** `audit_temporal_leakage()` and `get_trials_as_of()` filter and redact post-cutoff `ACTUAL` final enrollments, later termination reasons, post-cutoff clinical results, retrospective regulatory approvals/recalls, and flag model pretraining `knowledge_cutoff` memorization risks before retrieval or evaluation.
- **Zero Missing-Outcome-as-Failure Errors:** Both `OutcomeClassification` (Pydantic validator) and `classify_program_outcomes()` prohibit classifying pending, ongoing, or undisclosed trials as `F01–F12` failures (`U01` / `U02` required).
- **Study-Family Deduplication:** `deduplicate_study_families()` groups multiple publications and registry snapshots sharing an `NCT` identifier into a single `StudyFamily` so correlated papers never inflate replication counts, meta-analyses, or Bayesian effective sample sizes.
- **Uncollapsed 7-Dimension Bayesian Confidence:** Scientific evidence strength, clinical endpoint success, meaningful benefit (`> MCID`), stage transition, regulatory outcome (including Module 3 CMC / CRL penalties), evidence completeness, and prediction reliability remain strictly separate distributions and never collapse into one composite score.

