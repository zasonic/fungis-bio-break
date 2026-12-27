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

Use `fbb` to route across **114 reviewed biological resources**, execute bounded queries across **19 zero-auth connectors**, pin **20 Hugging Face biological foundation models**, build explicit **SSSOM taxonomy crosswalks**, export **FAIR data packages**, and cryptographically verify every captured byte.

## Core Scientific & Provenance Invariants

1. **Never merge cross-source taxonomies silently:** GBIF usage keys, NCBI TaxIDs, ChecklistBank usage IDs, and Global Names Verifier candidates represent source assertions, not universal consensus. Build an SSSOM table (`fbb crosswalk build <run_dir>`) and review `crosswalk-conflicts.json` before joining across checklists.
2. **Never infer organism origin from chemical or model lookups:** `pubchem`, `chembl` (molecules/bioactivity), `chebi`, and `huggingface-hub` always emit `taxa=[]`. Require an explicit producer-organism assertion (e.g., NPAtlas, MIBiG, or curated primary literature) before claiming biosynthesis.
3. **Never treat literature hits or model predictions as ground truth:** `europe-pmc` and `openalex` hits (`taxa=[]`) are bibliographic matches; `alphafold-db` and Hugging Face checkpoints require confidence and domain-applicability inspection.
4. **Respect domain boundaries:** Yeasts remain fungi (`--gbif-kingdom Fungi` + `--organism yeast`). Archaea are never relabelled as bacteria (`--gbif-kingdom Archaea` or `--gbif-kingdom Bacteria`; `--gbif-kingdom` scopes GBIF only, while BacDive preserves native `Bacteria` vs `Archaea` domain labels).
5. **Enforce rights before commercial use:** Pass `--commercial-safe` to exclude unverified or `CC-BY-NC` sources, recipes, and models, and to restrict GBIF occurrences and iNaturalist observations/photos to `CC0` / `CC-BY` / `CC-BY-SA`.

## Standard Workflows

### 1. Discover Atlas Sources, Recipes, Domain Packs, and Foundation Models

```bash
fbb sources validate
fbb sources list --organism fungi --connector live
fbb sources list --organism bacteria --commercial-safe
fbb pack list
fbb models list --pack mycorrhizal-ecology
fbb models list --commercial-safe
```

### 2. Run a Fault-Isolated Domain Pack + Offline Cryptographic Audit

```bash
# Available packs: mycorrhizal-ecology, clinical-famr, natural-products, yeast-systems, prokaryote-strains
fbb pack run mycorrhizal-ecology "Pleurotus ostreatus" --limit 5 --output-root runs
fbb verify runs/pack-mycorrhizal-ecology-<timestamp>

# Commercial-safe execution + strict post-run audit
fbb pack run prokaryote-strains "Escherichia coli" --limit 5 --commercial-safe --output-root runs
fbb verify runs/pack-prokaryote-strains-<timestamp> --commercial-safe
```

### 3. Targeted Name Resolution, Collection, & Chemical/Identifier Lookups

```bash
# Multi-checklist resolution + SSSOM crosswalk
fbb resolve "Candida auris" --sources gbif,ncbi-taxonomy,checklistbank,global-names-verifier --limit 5
fbb crosswalk build runs/<run_id>
fbb crosswalk validate runs/<run_id>/crosswalk.sssom.tsv

# Chemical, bioactivity, media, strain, and structure lookups
fbb compound "BSYNRYMUTXBXSQ-UHFFFAOYSA-N" --namespace inchikey
fbb lookup chembl "fluconazole" --limit 5
fbb lookup chembl "target:CHEMBL5463"
fbb lookup chebi "CHEBI:27732"
fbb lookup straininfo "ATCC 29066"
fbb lookup mediadive "1"
fbb alphafold "P10613"
```

### 4. Inspect Revision-Pinned Hugging Face Biological Foundation Models (Zero Weights Downloaded)

```bash
# Pin exact 40-char commit SHA, LFS SHA-256 weight digests, license, and custom-code flags
fbb models show fungihelixseek-taxonomy
fbb models inspect bioclip-2 --output-root runs
fbb models inspect bacformer --commercial-safe --output-root runs
```

### 5. Versioned Dataset Downloads, FAIR Exports, and Citations

```bash
fbb fetch list
fbb fetch run madin-traits-v1 --commercial-safe --output-dir data/raw
fbb verify data/raw/madin-traits-v1/v1.0.0 --commercial-safe

fbb export frictionless runs/<run_id>
fbb export rocrate runs/<run_id>
fbb cite runs/<run_id> --format markdown
```

### 6. Model Context Protocol (MCP) Server

Run `fbb mcp` for full tool schemas or `fbb mcp --compact` for two-tool progressive discovery (`search_tools` + `call_tool`).
