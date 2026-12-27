# Evidence-gated roadmap

This roadmap uses capability waves rather than calendar commitments. Each wave has an exit gate; incomplete or failed gates remain visible instead of being described as finished.

## Wave 1 — federated discovery slice (delivered in v0.1.0)

**Deliverables:** source atlas, seven executable connectors, normalized assertions, raw-response capture, checksums, per-source statuses, offline tests, and small live smoke tests.

**Exit gate:** clean package build; registry/connector consistency; offline suite passes; live failures are reported explicitly; no silent taxonomy or biological-association merging.

## Wave 1b — bacterial and yeast expansion (delivered in v0.2.0)

**Deliverables:** explicit organism-routing tags, a yeast source filter, kingdom-selectable GBIF queries with Fungi as the default, a paginated BacDive REST v2 connector, and specialist bacterial/archaeal and yeast atlas entries.

**Exit gate:** bacterial and yeast live queries produce schema-valid records; BacDive preserves full nested records and domain labels; pagination or missing-ID shortfalls set `complete=false`; all offline tests and registry/connector checks pass.

## Wave 2 — versioned fungal and microbial downloads (delivered in v0.3.0)

**Deliverables:** declarative download recipes (`registry/recipes.yaml`), `fbb fetch` CLI with byte ceilings, SHA-256 checksums, release DOI/version capture, license verification gate, immutable raw files, and HTTP `Range` resumable runs.

**Go/no-go gate:** official stable download location and redistribution terms are verified. Do not scrape interactive sites or bypass registration.

## Wave 3 — explicit taxonomy crosswalks (delivered in v0.3.0, expanded with ChecklistBank in v0.4.0)

**Deliverables:** `fbb crosswalk build` & `validate`, versioned source-pair SSSOM TSV crosswalk tables, exact/broader/narrower/related relationship types, automated conflict reports, and reviewer status fields.

**Exit gate:** known synonym, homonym, rank, and one-to-many fixtures pass; no match is promoted to `skos:exactMatch` from name strings alone.

## Wave 4 — analysis-ready local views (delivered in v0.3.0)

**Deliverables:** `fbb export` (`tabular`, `frictionless` `datapackage.json`, `rocrate` 1.1 `ro-crate-metadata.json`, optional `duckdb`/Parquet views), `fbb cite` dataset-level citation and rights reports (Markdown, BibTeX, CSL-JSON), and `fbb mcp` stdio Model Context Protocol server.

**Exit gate:** record counts and identifiers reconcile with JSONL; export validation passes; derived tables retain provenance keys.

## Wave 5 — declarative domain packs & full modality connectors (delivered in v0.4.0)

**Deliverables:** five additional zero-auth connectors (`globi`, `checklistbank`, `chembl`, `chebi`, `inaturalist`), explicit `CID`/`InChIKey` namespaces on `pubchem`, and five declarative domain packs (`mycorrhizal-ecology`, `clinical-famr`, `natural-products`, `yeast-systems`, `prokaryote-strains`).

**Exit gate per pack:** source capabilities, limitations, offline test fixtures, and rights metadata are schema-validated; optional upstream outages are isolated in `degraded_sources` and cannot block core execution.

## Wave 6 — revision-pinned foundation models, offline verification, commercial-safe gating & portable agent skills (delivered in v0.5.0)

**Deliverables:**
- Zero-weight Hugging Face Hub provenance connector (`huggingface-hub`) and curated 20-entry biological foundation-model registry (`registry/models.yaml`, `fbb models list|show|inspect`, `schemas/model-spec.schema.json`) pinned to 40-character Git commit SHAs across fungal DNA/ITS barcoding (`FungiHelixSeek*`), prokaryotic/mixed-modality genomes (`Bacformer`, `gLM2`, `Evo 2`), organismal vision (`BioCLIP 2/2.5`, `FungiTastic`), protein structure/co-folding (`ESMC`, `ProstT5`, `SaProt`, `Boltz-2`), and tandem MS2 metabolomics (`ICEBERG`, `MIST-CF`, `FraGNNet`, `MoLFormer-XL`).
- Offline cryptographic SHA-256, JSON Schema, SSSOM, and rights auditor (`fbb verify`, `schemas/verification-report.schema.json`).
- End-to-end `--commercial-safe` license gate down to individual GBIF occurrences and iNaturalist photos.
- Portable Agent Skill (`skills/fungis-bio-break/SKILL.md`), `plugin.json`, schema-validated BioContextAI Registry descriptor (`biocontext-meta.yaml`), MCP protocol version negotiation, and `fbb mcp --compact` progressive tool discovery.

**Exit gate:** zero ML weights bundled in core dependencies; every curated checkpoint pins a 40-char SHA and explicit `commercial_safe` classification; tampered raw payloads or non-commercial leaks fail `fbb verify`; live smoke tests verify pinned Hugging Face checkpoints and `--commercial-safe` pack bundles end-to-end.

## Explicitly out of scope until justified

A replacement taxonomy, a monolithic copied data lake, unversioned web scraping, a dashboard without a demonstrated user workflow, and AI-generated biological links treated as evidence.
