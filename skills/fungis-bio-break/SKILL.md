---
name: fungis-bio-break
description: >-
  Provenance-first fungal, yeast, bacterial, and archaeal data aggregation, SSSOM taxonomic
  crosswalk construction, FAIR data packaging, Hugging Face biological foundation-model pinning,
  and commercial-safe license gating via the `fbb` CLI and MCP server. Use when querying or
  integrating mycology, yeast systems, prokaryotic strain/media, natural-product chemistry,
  antifungal/antibacterial resistance (fAMR/AMR), or ecological interaction datasets.
---

# Fungi's Bio Break (`fbb`)

Use `fbb` to route across **121 reviewed biological and pharmaceutical resources**, execute bounded queries across **26 zero-auth connectors**, crawl **11 live RSS/Atom/REST delta feeds**, pin **32 Hugging Face biological and medical foundation models**, build explicit **SSSOM taxonomy crosswalks**, run the **22-step bitemporal fungal & bacterial pharmaceutical research intelligence workflow**, compile **SQLite/CSV/PostgreSQL+pgvector/DuckDB migration bundles**, export **FAIR data packages**, and cryptographically verify every captured byte.

## Core Scientific & Provenance Invariants

1. **Never merge cross-source taxonomies silently:** GBIF usage keys, NCBI TaxIDs, ChecklistBank usage IDs, and Global Names Verifier candidates represent source assertions, not universal consensus. Build an SSSOM table (`fbb crosswalk build <run_dir>`) and review `crosswalk-conflicts.json` before joining across checklists.
2. **Never infer organism origin from chemical or model lookups:** `pubchem`, `chembl` (molecules/bioactivity), `chebi`, and `huggingface-hub` always emit `taxa=[]`. Require an explicit producer-organism assertion (e.g., NPAtlas, MIBiG, or curated primary literature) before claiming biosynthesis.
3. **Never treat literature hits, pending trials, or LLM confidence as ground truth:** `europe-pmc`, `pubmed`, `crossref`, and `openalex` hits (`taxa=[]`) are bibliographic matches; missing or pending trials classify as `U01`/`U02` (never `F01–F12` failures); LLM self-reported confidence never enters 7-dimension Bayesian posteriors.
4. **Respect domain boundaries:** Yeasts remain fungi (`--gbif-kingdom Fungi` + `--organism yeast`). Archaea are never relabelled as bacteria (`--gbif-kingdom Archaea` or `--gbif-kingdom Bacteria`; `--gbif-kingdom` scopes GBIF only, while BacDive preserves native `Bacteria` vs `Archaea` domain labels).
5. **Enforce rights before commercial use:** Pass `--commercial-safe` to exclude unverified or `CC-BY-NC` sources, recipes, and models, and to restrict GBIF occurrences and iNaturalist observations/photos to `CC0` / `CC-BY` / `CC-BY-SA`.

## Standard Workflows

### 1. Discover Atlas Sources, Recipes, Feeds, Domain Packs, and Foundation Models

```bash
fbb sources validate
fbb sources list --organism fungi --connector live
fbb sources list --organism bacteria --commercial-safe
fbb feeds list
fbb pack list
fbb models list --commercial-safe
```

### 2. Run a Fault-Isolated Domain Pack + Offline Cryptographic Audit

```bash
# Available packs: mycorrhizal-ecology, clinical-famr, natural-products, yeast-systems, prokaryote-strains, fungal-pharma, bacterial-pharma
fbb pack run mycorrhizal-ecology "Pleurotus ostreatus" --limit 5 --output-root runs
fbb verify runs/pack-mycorrhizal-ecology-<timestamp>

# Commercial-safe execution + strict post-run audit
fbb pack run prokaryote-strains "Escherichia coli" --limit 5 --commercial-safe --output-root runs
fbb verify runs/pack-prokaryote-strains-<timestamp> --commercial-safe
```

### 3. Fungal & Bacterial Pharmaceutical Intelligence, Feeds, & Migration (`v0.8.0`)

```bash
fbb pharma hardware
fbb pharma roles
fbb pharma resolve "cefiderocol" --live
fbb pharma investigate "SER-109" --cutoff 2026-12-28 --dashboard runs/pharma/dashboard.html
fbb pharma import-aact /path/to/aact_pipe_export.zip --drug "rezafungin" --cutoff 2024-01-01
fbb pharma import-orange-book /path/to/orange_book.zip --drug "rezafungin" --cutoff 2024-01-01
fbb pharma benchmark --limit 5 --dashboard runs/pharma-benchmark/dashboard.html
fbb feeds crawl fda-drugs-whats-new-rss,openfda-crl-delta-api --limit 5 --warehouse runs/pharma/warehouse.sqlite
fbb variables runs/ --output runs/consolidated_variables_schema.txt
fbb migrate runs/ --output-dir runs/migrated --dialect all
```

### 4. Targeted Name Resolution, Collection, & Chemical/Clinical Lookups

```bash
fbb resolve "Candida auris" --sources gbif,ncbi-taxonomy,checklistbank,global-names-verifier --limit 5
fbb crosswalk build runs/<run_id>
fbb compound "BSYNRYMUTXBXSQ-UHFFFAOYSA-N" --namespace inchikey
fbb lookup chembl "fluconazole" --limit 5
fbb lookup clinicaltrials-gov "NCT03183128"
fbb lookup openfda "ibrexafungerp"
fbb lookup fda-crl-archive "NDA 208564"
fbb lookup dailymed "VOWST"
fbb lookup rxnorm "rezafungin"
```

### 5. Inspect Revision-Pinned Hugging Face Foundation & Medical Models (Zero Weights Downloaded)

```bash
fbb models show deberta-clinicaltrials-nli
fbb models inspect bioclip-2 --output-root runs
fbb models inspect clinseek-35b-a3b --commercial-safe --output-root runs
```

### 6. Model Context Protocol (MCP) Server

Run `fbb mcp` for full tool schemas or `fbb mcp --compact` for two-tool progressive discovery (`search_tools` + `call_tool`).
