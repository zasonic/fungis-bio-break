# Fungi’s Bio Break

**A provenance-first fungal, yeast, and bacterial biodiversity and pharmaceutical research intelligence CLI, 121-source atlas, 38-table bitemporal evidence warehouse, 32-model Hugging Face registry, and MCP server.**

Fungi’s Bio Break connects established biodiversity, bioinformatics, clinical-trial, and FDA regulatory resources instead of trying to replace them. It helps researchers trace fungal, yeast, and bacterial biology from taxonomy, strains, growth media, genomes, proteins, structures, and biosynthetic scaffolds all the way through clinical trials, FDA eCTD Modules 1–5, multidimensional failure intelligence, and 7-dimension Bayesian confidence without requiring ChatGPT or proprietary cloud AI APIs.

[![Validation: offline test suite](https://img.shields.io/badge/tests-passing-brightgreen.svg)](docs/VALIDATION_REPORT.md)
[![License: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-green.svg)](pyproject.toml)

## Why this exists

The hard problem is not a lack of databases. It is finding the right resource, preserving its provenance, preventing temporal leakage, and avoiding false joins between incompatible taxonomies, strains, formulations, and clinical endpoints. This repository is therefore a **federated assertion collector and self-hosted pharmaceutical evidence engine**, not a new nomenclatural authority or a proprietary-LLM wrapper.

- **Reuse before rebuild:** routes across 121 curated resources including GBIF, MycoBank, UNITE, ChecklistBank, FungiDB, SGD, PomBase, BacDive, GTDB, LPSN, StrainInfo, MediaDive, GloBI, iNaturalist, ChEMBL, ChEBI, PubChem, NPAtlas, MIBiG, FungAMR, ClinicalTrials.gov v2, openFDA, DailyMed, RxNorm, PubMed, Crossref, and Hugging Face Hub.
- **Explicit organism routing:** filter the atlas for `fungi`, `yeast`, `bacteria`, or `archaea`; yeasts remain fungi, and archaea are never silently treated as bacteria.
- **Strain-to-NDA pharmaceutical intelligence (`v0.8.0`):** bitemporal 38-table Silver/Gold warehouse, bulk `AACT` (`fbb pharma import-aact`) and `FDA Orange Book` (`fbb pharma import-orange-book`) loaders, live `FDA Complete Response Letters` (`fda-crl-archive`), zero-hardcode dynamic live drug resolution (`fbb pharma resolve --live`), deterministic-first drug/code/brand resolution (`SER-109` ↔ `Vowst`, `CD101` ↔ `Rezzayo`), deep `ClinicalTrials.gov` `resultsSection.outcomeMeasuresModule` arm/p-value & NI margin evaluation, `PubMed` `efetch` XML structured abstract extraction, FDA eCTD Modules 1–5 & ICH guidance tracking, `S01–S05` / `F01–F12` / `U01–U05` outcomes (`0` missing-as-failure), 13-dimension study similarity, deterministic biostatistics, 7-dimension uncollapsed Bayesian posteriors, independent adversarial claim challenger, and a self-contained 6-view HTML evidence explorer.
- **Zero-hardcode RSS/Atom & REST delta crawler (`v0.8.0`):** `fbb feeds` monitors `11` verified zero-auth feeds (`ClinicalTrials.gov`, `DailyMed`, `FDA`, `openFDA CRL`, `Europe PMC` articles & preprints) plus arbitrary ad-hoc `--url` feeds and `--topic`/`--since` delta queries with `ETag` (`304 Not Modified`), cursor, and `seen_ids` checkpoints.
- **Automated database migration compiler & `.txt` variable manifests:** every database pull, download, pack, export, snapshot import, feed crawl, and SQLite warehouse writes `variables_schema.txt` (or `<db_stem>_variables.txt`); `fbb migrate` consolidates them into `consolidated.sqlite` (FK-verified), RFC-4180 CSVs, PostgreSQL 16+/`pgvector` DDL + `\copy` scripts, optional DuckDB/Parquet, `variables_schema.txt`, and `migration_manifest.json`.
- **No invented biological or clinical links (zero mock/dummy data repo-wide):** a literature keyword hit is not an organism association; a compound lookup is not evidence of biosynthesis; missing/pending trials are never classified as failures; LLM self-reported confidence is never used as a probability; automated CI hygiene tests enforce zero synthetic/placeholder identifiers across `src/`, `registry/`, `scripts/`, and `tests/`.
- **Verifiable & commercial-safe bundles:** `fbb verify` re-computes SHA-256 digests and audits JSON Schemas, SSSOM rules, and `variables_schema.txt` headers offline, while `--commercial-safe` gates sources, recipes, models, occurrences, and citizen-science media to verified commercial-permissive terms.
- **Portable Agent Skill & MCP Server:** includes [`skills/fungis-bio-break/SKILL.md`](skills/fungis-bio-break/SKILL.md), [`plugin.json`](plugin.json), [`biocontext-meta.yaml`](biocontext-meta.yaml), and `fbb mcp [--compact]`.

## Quick start

```bash
git clone https://github.com/zasonic/fungis-bio-break.git
cd fungis-bio-break
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'

# Discover bacterial, yeast, fungal, clinical, and commercial-safe resources
fbb sources list --organism bacteria
fbb sources list --organism yeast --commercial-safe

# Existing fungal & bacterial biodiversity behavior remains intact
fbb resolve "Pleurotus ostreatus" --sources gbif,ncbi-taxonomy,checklistbank,global-names-verifier --limit 3
fbb collect "Pleurotus ostreatus" --sources gbif,globi,inaturalist,uniprot,europe-pmc,openalex --limit 5
fbb resolve "Escherichia coli" --gbif-kingdom Bacteria --limit 3
fbb collect "Escherichia coli" --sources bacdive,straininfo,gbif,uniprot --gbif-kingdom Bacteria --limit 5

# Identifier, chemical, clinical trial, and FDA regulatory lookups
fbb compound "psilocybin"
fbb compound "BSYNRYMUTXBXSQ-UHFFFAOYSA-N" --namespace inchikey
fbb lookup chembl "CHEMBL25"
fbb lookup chebi "CHEBI:27732"
fbb lookup clinicaltrials-gov "NCT03183128"
fbb lookup openfda "ibrexafungerp"
fbb lookup fda-crl-archive "NDA 208564"
fbb lookup dailymed "VOWST"
fbb lookup rxnorm "rezafungin"
fbb lookup pubmed "rezafungin ReSTORE trial"
fbb lookup crossref "10.1007/s00108-022-01346-4"

# Wave 2-6: downloads, SSSOM crosswalks, FAIR exports, domain packs, HF models, & offline SHA-256 verification
fbb fetch list --commercial-safe
fbb pack list
fbb pack run fungal-pharma "Aspergillus terreus" --limit 3
fbb pack run bacterial-pharma "Streptomyces roseosporus" --limit 3
fbb models list --commercial-safe
fbb models inspect deberta-clinicaltrials-nli --commercial-safe
fbb verify runs/<run_or_pack_dir> --commercial-safe

# Wave 7-8 (v0.8.0): Pharma Intelligence, CRLs, Orange Book, Live Feeds, & Migration Compiler
fbb pharma hardware
fbb pharma roles
fbb pharma resolve "cefiderocol" --live
fbb pharma investigate "SER-109" --cutoff 2026-12-28 --dashboard runs/pharma/dashboard.html
fbb pharma import-aact /path/to/aact_pipe_export.zip --drug "rezafungin" --cutoff 2024-01-01
fbb pharma import-orange-book /path/to/orange_book.zip --drug "rezafungin" --cutoff 2024-01-01
fbb pharma benchmark --limit 5 --dashboard runs/pharma-benchmark/dashboard.html
fbb feeds list
fbb feeds crawl fda-drugs-whats-new-rss,openfda-crl-delta-api --limit 5 --warehouse runs/pharma/warehouse.sqlite
fbb variables runs/ --output runs/consolidated_variables_schema.txt
fbb migrate runs/ --output-dir runs/migrated --dialect all

# Model Context Protocol (MCP) server over stdio (full or --compact two-tool discovery)
fbb mcp
fbb mcp --compact
```

`--gbif-kingdom` affects **GBIF only**; it does not pretend to filter other sources. BacDive covers bacterial and archaeal strains and preserves the source’s native `domain`. Yeasts need no separate GBIF kingdom: use the default `Fungi` scope and the atlas’s `--organism yeast` filter for specialist routing.

Each query creates an isolated directory such as:

```text
runs/20261227T084500Z-a1b2c3d4/
├── manifest.json         # query, statuses, files, hashes, limitations
├── records.jsonl         # normalized source assertions
├── statuses.json         # success / empty / error and completeness per source
├── variables_schema.txt  # all pulled variables, column names, types, keys, and migration mappings
└── raw/                  # exact JSON/XML response bytes, content-addressed
    └── ...
```

Open **[the generated source atlas](docs/SOURCES.md)** directly, or regenerate it after editing the YAML with `python scripts/generate_atlas.py`.

## Executable coverage (26 zero-auth connectors)

| Source | Operation | What it returns | Important boundary |
|---|---|---|---|
| GBIF | `resolve`, `collect` | Kingdom-scoped name match and bounded occurrence records | Fungi is the default; Bacteria/Archaea require `--gbif-kingdom`; `--commercial-safe` filters occurrences/media to `CC0`/`CC BY 4.0` |
| NCBI Taxonomy | `resolve` | Exact scientific-name lookup and native taxon IDs | NCBI and GBIF matches are not silently merged |
| ChecklistBank | `resolve`, `lookup` | Exact scientific-name usage search (default `3LR` COL release) and `<datasetKey>:<taxonId>` lookup | Hosted checklist usage IDs and rights are dataset-specific |
| Global Names Verifier | `resolve` | Multi-checklist scientific name verification candidates | `bestResult` and scores never establish taxonomic equivalence |
| BacDive | `collect --sources bacdive` | Exact taxonomy-to-ID lookup and full nested bacterial/archaeal strain records | Partial pages or missing IDs set `complete=false`; DSMZ requests commercial contact |
| StrainInfo | `collect`, `lookup` | Cross-collection strain (`SI-ID`) and deposit (`SI-DP`) resolution with versioned DOIs | `SI-ID` and deposit `SI-DP` remain separate; cite versioned strain DOIs |
| MediaDive | `lookup` | Standardized cultivation media recipes and strain-medium links (`<id>`, `ccno:<CCNO>`, `bacdive:<ID>`) | Recipes preserve nested solutions/ingredients and do not assert species-wide growth |
| GloBI | `collect` | Source-attributed ecological and pathogen–host interaction statements (`json.v2`) | Preserves primary study citations without asserting consensus host ranges |
| iNaturalist | `collect` | Community fungal/yeast observations with geoprivacy flags and per-photo media metadata | `research` grade ≠ herbarium voucher; `--commercial-safe` restricts to `cc0`/`cc-by`/`cc-by-sa` |
| UniProtKB | `collect` | Protein records associated by UniProt with the source organism | Entry coverage and annotation quality vary |
| InterPro | `collect`, `lookup` | Protein family/domain entry search and IPR/Pfam/UniProt signature lookups | Predicted domain signatures are not experimental evidence |
| Europe PMC | `collect` | Literature metadata from a bounded phrase search | A search hit does not establish a biological relationship |
| PubMed | `collect`, `lookup` | NCBI E-utilities `esummary` + `efetch.fcgi` XML structured abstracts, `<DataBankList>` `NCT` links, MeSH/chemical terms, and retraction flags | Citations open; abstracts and PMC articles carry distinct reuse rights |
| Crossref | `collect`, `lookup` | DOI metadata, publication dates, `update-to` retraction/erratum links, and funder disclosures | Metadata open; publisher abstracts retain copyright |
| OpenAlex | `collect`, `lookup` | Open scholarly graph works search and DOI/Work-ID lookup | Optional `OPENALEX_EMAIL`/`OPENALEX_API_KEY` are redacted |
| RCSB PDB | `collect` | Experimental structure entries matching source-organism criteria | Inspect entity metadata before assigning every chain to the taxon |
| PubChem | `compound`, `lookup` | Name/synonym, `cid:<CID>`, or 27-char `InChIKey` compound identity and properties | Organism origin or bioactivity is not inferred (`taxa=[]`) |
| ChEMBL | `lookup` | Molecule (`CHEMBL...`, InChIKey, or name), `target:<ID>`, and `activity:<ID>` bioactivities | Retains assay units and target organism without inferring producer taxon |
| ChEBI | `lookup` | ChEBI 2.0 chemical entity (`CHEBI:<id>`) and `es_search/` ontology lookups | Chemical roles never imply organism biosynthesis (`taxa=[]`) |
| AlphaFold DB | `alphafold`, `lookup` | Predicted-model metadata by UniProt accession | Predictions require pLDDT/PAE confidence inspection |
| Hugging Face Hub | `models inspect`, `lookup` | Zero-weight model & dataset metadata with 40-char Git commit SHAs and LFS SHA-256 digests | Core CLI downloads zero weights; model outputs never override primary evidence |
| ClinicalTrials.gov | `collect`, `lookup` | API v2 protocol, arms, `resultsSection.outcomeMeasuresModule` arm denominators/p-values, SAE summaries, and bitemporal post dates | Compare `first_post_date` / `results_first_post_date` against `prediction_cutoff` |
| openFDA | `lookup` | CDER `Drugs@FDA` approvals, CDER/CBER SPL labels, and Module 3 CMC enforcement recalls (Lucene ` OR ` queries) | HTTP 404 `NOT_FOUND` is captured as `0` records, not an adapter error |
| FDA CRL Archive | `lookup` | openFDA Transparency Complete Response Letters (`api.fda.gov/transparency/crl.json`) with ISO dates & eCTD deficiency tagging | Only publicly disclosed CRLs appear; HTTP 404 `NOT_FOUND` is captured as `0` records |
| DailyMed | `lookup` | Versioned Structured Product Labeling (`setid` UUID or `drug_name`) | Essential for CBER-regulated Live Biotherapeutic Products (e.g. `Vowst` / `SER-109`) |
| RxNorm | `lookup` | Deterministic drug concept `RxCUI` resolution, synonyms, and ATC/UNII cross-codes | Preserves distinct salts and dosage forms without false merging |

### Declarative Domain Packs (`registry/packs.yaml`), Feeds (`registry/feeds.yaml`), & AI Registry (`registry/models.yaml`)

`registry/packs.yaml` defines **7 fault-isolated domain packs** (`mycorrhizal-ecology`, `clinical-famr`, `natural-products`, `yeast-systems`, `prokaryote-strains`, `fungal-pharma`, `bacterial-pharma`) paired with **11 live feeds**, **7 download recipes**, **20 exported JSON Schemas**, and **32 revision-pinned Hugging Face models** (`20` biological/chemical foundation models + `12` self-hosted medical NLP/retrieval/reasoning models).

## Documentation & Methodology Suite

`registry/sources.yaml` catalogs **121 reviewed resources**. See:
- **[Sources](docs/SOURCES.md)** & **[Data Sources](docs/DATA_SOURCES.md)**
- **[Architecture](docs/ARCHITECTURE.md)**, **[Existing System Audit](docs/EXISTING_SYSTEM_AUDIT.md)**, & **[Integration Plan](docs/INTEGRATION_PLAN.md)**
- **[Data Dictionary (38 Tables)](docs/DATA_DICTIONARY.md)** & **[Model Registry (32 HF Models)](docs/MODEL_REGISTRY.md)**
- **[Evidence & Challenger Framework](docs/EVIDENCE_FRAMEWORK.md)** & **[FDA eCTD Framework](docs/FDA_DOCUMENT_FRAMEWORK.md)**
- **[13D Similarity Methodology](docs/SIMILARITY_METHODOLOGY.md)** & **[Biostatistics & 7D Bayesian Confidence](docs/CONFIDENCE_METHODOLOGY.md)**
- **[Live Microbial Benchmark Results](docs/BENCHMARK_RESULTS.md)**, **[Validation Report](docs/VALIDATION_REPORT.md)**, **[Known Limitations](docs/KNOWN_LIMITATIONS.md)**, & **[Implementation Status](docs/IMPLEMENTATION_STATUS.md)**

## Development

```bash
python -m pip install -e '.[dev]'
ruff check src tests scripts
pytest
python scripts/generate_atlas.py
python scripts/export_schemas.py
python -m build                  # after: python -m pip install build
```

Unit tests use mocked HTTP transport and never require live APIs. Matrix CI and scheduled live API smoke workflows run in `.github/workflows/` (mirrored in `automation/`).

## License and citation

Original code is released under the [MIT License](LICENSE). Upstream data and third-party Hugging Face checkpoints retain their original rights and attribution requirements; the software license does not relicense source data or model weights. Cite this software using [CITATION.cff](CITATION.cff), and cite every upstream resource, dataset, or model used in your work.
