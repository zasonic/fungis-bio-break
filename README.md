# Fungi’s Bio Break

**A provenance-first fungal, yeast, and bacterial data aggregation CLI and source atlas.**

Fungi’s Bio Break connects established biodiversity and bioinformatics resources instead of trying to replace them. It helps researchers discover records across taxonomy, strains, occurrences, genomes, proteins, structures, chemistry, traits, interactions, culture collections, and literature while retaining native identifiers, exact response snapshots, and per-source limitations.

[![Validation: offline test suite](https://img.shields.io/badge/tests-passing-brightgreen.svg)](docs/VALIDATION.md)
[![License: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-green.svg)](pyproject.toml)

## Why this exists

The hard problem is not a lack of databases. It is finding the right resource, preserving its provenance, and avoiding false joins between incompatible taxonomies, strains, and evidence types. This repository is therefore a **federated assertion collector**, not a new nomenclatural authority or a monolithic copied data lake.

- **Reuse before rebuild:** routes to GBIF, MycoBank, UNITE, ChecklistBank, FungiDB, SGD, PomBase, BacDive, GTDB, LPSN, BV-BRC, StrainInfo, MediaDive, GloBI, iNaturalist, ChEMBL, ChEBI, NPAtlas, FungAMR, BioGRID, IntAct, and other established resources.
- **Explicit organism routing:** filter the atlas for `fungi`, `yeast`, `bacteria`, or `archaea`; yeasts remain fungi, and archaea are never silently treated as bacteria.
- **Evidence over false certainty:** source disagreement, sparse records, empty responses, incomplete pagination, and failures remain visible.
- **No invented biological links:** a literature keyword hit is not an organism association; a compound lookup is not evidence of organism origin; a predicted interaction is not an experimental result.
- **Reproducible small queries:** raw JSON, SHA-256 hashes, request URLs, timestamps, normalized JSONL, and run manifests.
- **Reviewed source atlas:** machine-readable routing metadata with organism groups, access, authentication, identifiers, connector status, and rights caveats.

## Quick start

```bash
git clone https://github.com/zasonic/fungis-bio-break.git
cd fungis-bio-break
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'

# Discover bacterial, yeast, and fungal resources
fbb sources list --organism bacteria
fbb sources list --organism yeast

# Existing fungal behavior remains the default
fbb resolve "Pleurotus ostreatus" --sources gbif,ncbi-taxonomy,checklistbank,global-names-verifier --limit 3
fbb collect "Pleurotus ostreatus" --sources gbif,globi,inaturalist,uniprot,europe-pmc,openalex --limit 5

# Bacterial lookup: GBIF scope is explicit; BacDive & StrainInfo use their own exact routes
fbb resolve "Escherichia coli" --gbif-kingdom Bacteria --limit 3
fbb collect "Escherichia coli" --sources bacdive,straininfo,gbif,uniprot --gbif-kingdom Bacteria --limit 5

# Identifier & compound lookups (names, CIDs, InChIKeys, ChEMBL, ChEBI, MediaDive, StrainInfo)
fbb compound "psilocybin"
fbb compound "cid:2244"
fbb compound "BSYNRYMUTXBXSQ-UHFFFAOYSA-N" --namespace inchikey
fbb lookup chembl "fluconazole"
fbb lookup chembl "CHEMBL25"
fbb lookup chebi "CHEBI:27732"
fbb lookup mediadive "1"
fbb lookup straininfo "ATCC 29066"
fbb lookup interpro "IPR000504"
fbb lookup openalex "10.1038/s41564-025-02084-7"
fbb alphafold "<UNIPROT_ACCESSION>"

# Wave 2: declarative, checksum-verified versioned dataset downloads
fbb fetch list
fbb fetch run fypo-obo

# Wave 3: explicit SSSOM taxonomy crosswalks & conflict reports
fbb crosswalk build runs/<run_id>
fbb crosswalk validate runs/<run_id>/crosswalk.sssom.tsv

# Wave 4: analysis-ready FAIR exports & citation/rights reports
fbb export frictionless runs/<run_id>
fbb export rocrate runs/<run_id>
fbb export duckdb runs/<run_id> --parquet   # requires pip install '.[analytics]'
fbb cite runs/<run_id> --format markdown

# Wave 5: declarative, fault-isolated multi-source domain packs
fbb pack list
fbb pack show mycorrhizal-ecology
fbb pack run mycorrhizal-ecology "Pleurotus ostreatus" --limit 3
fbb pack run prokaryote-strains "Escherichia coli" --limit 3

# Model Context Protocol (MCP) server over stdio for AI research agents
fbb mcp
```

`--gbif-kingdom` affects **GBIF only**; it does not pretend to filter other sources. BacDive covers bacterial and archaeal strains and preserves the source’s native `domain`. Yeasts need no separate GBIF kingdom: use the default `Fungi` scope and the atlas’s `--organism yeast` filter for specialist routing.

Each query creates an isolated directory such as:

```text
runs/20261227T021500Z-a1b2c3d4/
├── manifest.json       # query, statuses, files, hashes, limitations
├── records.jsonl       # normalized source assertions
├── statuses.json       # success / empty / error and completeness per source
└── raw/                # exact JSON response bytes, content-addressed
    └── ...
```

Open **[the generated source atlas](docs/SOURCES.md)** directly, or regenerate it after editing the YAML with `python scripts/generate_atlas.py`.

## Executable coverage (18 zero-auth connectors)

| Source | Operation | What it returns | Important boundary |
|---|---|---|---|
| GBIF | `resolve`, `collect` | Kingdom-scoped name match and bounded occurrence records | Fungi is the default; Bacteria/Archaea require `--gbif-kingdom`; matches are candidates, not universal decisions |
| NCBI Taxonomy | `resolve` | Exact scientific-name lookup and native taxon IDs | NCBI and GBIF matches are not silently merged |
| ChecklistBank | `resolve`, `lookup` | Exact scientific-name usage search (default `3LR` COL release) and `<datasetKey>:<taxonId>` lookup | Hosted checklist usage IDs and rights are dataset-specific |
| Global Names Verifier | `resolve` | Multi-checklist scientific name verification candidates | `bestResult` and scores never establish taxonomic equivalence |
| BacDive | `collect --sources bacdive` | Exact taxonomy-to-ID lookup and full nested bacterial/archaeal strain records | Partial pages or missing IDs set `complete=false`; empty sections are not negative findings |
| StrainInfo | `collect`, `lookup` | Cross-collection strain (`SI-ID`) and deposit (`SI-DP`) resolution with versioned DOIs | `SI-ID` and deposit `SI-DP` remain separate; cite versioned strain DOIs |
| MediaDive | `lookup` | Standardized cultivation media recipes and strain-medium links (`<id>`, `ccno:<CCNO>`, `bacdive:<ID>`) | Recipes preserve nested solutions/ingredients and do not assert universal growth across a species |
| GloBI | `collect` | Source-attributed ecological and pathogen–host interaction statements (`json.v2`, `includeObservations=true`) | Preserves primary study citations and partner taxa without asserting symmetric consensus host ranges |
| iNaturalist | `collect` | Community fungal/yeast observations with geoprivacy flags and per-photo media metadata | `research` grade ≠ herbarium voucher determination; observation and photo `license_code` values apply independently (`null` = all rights reserved) |
| UniProtKB | `collect` | Protein records associated by UniProt with the source organism | Entry coverage and annotation quality vary |
| InterPro | `collect`, `lookup` | Protein family/domain entry search and IPR/Pfam/UniProt signature lookups | Predicted domain signatures are not direct experimental evidence or organism assertions |
| Europe PMC | `collect` | Literature metadata from a bounded phrase search | A search hit does not establish a biological relationship |
| OpenAlex | `collect`, `lookup` | Open scholarly graph works search and DOI/Work-ID lookup | A search hit does not establish a biological relationship; optional `OPENALEX_EMAIL`/`OPENALEX_API_KEY` are redacted |
| RCSB PDB | `collect` | Experimental structure entries matching source-organism criteria | Inspect entity metadata before assigning every chain to the taxon |
| PubChem | `compound`, `lookup` | Name/synonym, `cid:<CID>`, or 27-char `InChIKey` compound identity and selected properties | Organism origin or bioactivity is not inferred (`taxa=[]`) |
| ChEMBL | `lookup` | Molecule (`CHEMBL...`, InChIKey, or name), `target:<ID>`, and `activity:<ID>` bioactivity lookups | Retains assay type, units, target organism, and pChEMBL values; molecule/activity lookups never infer producer organism |
| ChEBI | `lookup` | ChEBI 2.0 chemical entity (`CHEBI:<id>`) and `es_search/` ontology/structure lookups | Chemical roles and ontology relations never imply organism biosynthesis (`taxa=[]`) |
| AlphaFold DB | `alphafold`, `lookup` | Predicted-model metadata by UniProt accession | Predictions require confidence inspection; they are not experimental structures |

Set an upper bound on runtime and scope with `--limit` (1–300). Several APIs have a lower per-request cap of 100, which is disclosed in the run status. BacDive follows enough 100-ID taxonomy pages and 100-record fetch batches to satisfy the requested bound. Other adapters remain bounded first-page queries. No connector retrieves a complete database export; use `fbb fetch` recipes or upstream versioned downloads for research-scale data.

`complete=true` means the requested bounded operation finished, not that the upstream database was exhaustively crawled. BacDive, StrainInfo, and GloBI set `complete=false` when they detect unfinished lookups, stream caps without total counts, contradictory counts, or missing requested records, even if partial records were normalized.

### Declarative Domain Packs (`registry/packs.yaml`)

`fbb pack run <pack_id> "<taxon>"` executes a curated, fault-isolated multi-source workflow (multi-checklist resolution, live collection, candidate SSSOM crosswalk generation, and Markdown citation/rights bundles) while listing paired `fbb fetch` download recipes and specialist `reference_sources`:

- `mycorrhizal-ecology` — GBIF + NCBI + ChecklistBank + GNVerifier resolution; GBIF + GloBI + iNaturalist + OpenAlex collection; FungalRoot & Species Fungorum EML recipes; UNITE / GlobalFungi / GlobalAMFungi / MycoDB / SPUN pointers.
- `clinical-famr` — pathogenic fungi/yeast resolution, StrainInfo deposits, UniProt/InterPro targets, Europe PMC/OpenAlex literature, ChEMBL/PubChem antifungal lookups, and FungAMR/WHO-FPPL/CARD/AFRBase routing.
- `natural-products` — producer-taxon proteins, domains, PDB structures, and literature paired with PubChem, ChEMBL, ChEBI, and AlphaFold lookups plus NPAtlas/COCONUT/MIBiG/antiSMASH-DB/GNPS pointers.
- `yeast-systems` — budding and fission yeast taxonomy, StrainInfo deposits, UniProt/InterPro/PDB functional records, FYPO ontology recipe, and SGD/PomBase/CGD/YEASTRACT+/Y1000+/Yeast-GEM/BioGRID routing.
- `prokaryote-strains` — bacterial and archaeal resolution (`default_gbif_kingdom: Bacteria`), BacDive + StrainInfo strain profiles, MediaDive cultivation lookups, and Madin traits + StrainDiscoveryDatabase Zenodo recipes.

### Optional NCBI & OpenAlex configuration

NCBI and OpenAlex requests work without credentials, but contact emails and API keys can be supplied through the environment when appropriate (and are automatically redacted from persisted manifests):

```bash
export NCBI_EMAIL="you@example.org"
export NCBI_API_KEY="<your-key>"        # optional; never commit this value
export OPENALEX_EMAIL="you@example.org"
export OPENALEX_API_KEY="<your-key>"    # optional; never commit this value
```

## Source atlas

`registry/sources.yaml` is the canonical registry, with **110 reviewed resources** in this release. It covers established resources across:

- fungal, yeast, bacterial, archaeal, and cross-organism taxonomy and nomenclature;
- strains, deposits, cultivation media, occurrences, specimens, citizen science, and multimodal images;
- ITS and rRNA references, environmental DNA, mycorrhiza, metagenomics, traits, conservation, and ecological interactions;
- genomes, annotations, expression, orthology, proteins, structures, metabolic models, and molecular interactions;
- enzymes, natural products, metabolites, spectra, compounds, fungal/bacterial AMR, virulence factors, and pathogen–host interactions;
- culture collections, literature, ontologies, and cross-resource identifier services.

Entries marked `download-only` or `registry-only` are not represented as working connectors. Rights marked for verification must be checked against the exact upstream release before reuse or redistribution. In particular, public API access is not a bulk-reuse license; CARD and VFDB have noncommercial terms, YEASTRACT+ has custom substantial-copy language, and unresolved JaponicusDB/eggNOG data terms remain explicit.

See **[Sources](docs/SOURCES.md)**, **[Architecture](docs/ARCHITECTURE.md)**, **[Provenance](docs/PROVENANCE.md)**, and the **[Validation record](docs/VALIDATION.md)**.

## Development

```bash
python -m pip install -e '.[dev]'
ruff check src tests scripts
pytest
python scripts/generate_atlas.py
python scripts/export_schemas.py
python -m build                  # after: python -m pip install build
```

Unit tests use mocked HTTP transport and never require live APIs. Matrix CI and scheduled live API smoke workflows run in `.github/workflows/` (mirrored in `automation/`). The live smoke workflow exercises small real queries across upstream endpoints and uploads the resulting provenance manifests as evidence.

## What “ultimate” means here

Breadth comes from the source ecosystem; reliability comes from explicit boundaries. This release does **not** claim to enumerate every bacterium or yeast, download every record, reconcile taxonomies automatically, clear every upstream license, or experimentally validate biological assertions. Capabilities are organized as evidence-gated waves in **[the roadmap](docs/ROADMAP.md)**.

## Contributing

Connector and atlas contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md). New adapters need official endpoint documentation, bounded queries, raw capture, explicit error states, offline fixtures, and tests that prevent unsupported biological joins. Do not scrape around authentication or access controls.

## License and citation

Original code is released under the [MIT License](LICENSE). Upstream data retain their original rights and attribution requirements; the software license does not relicense source data. Cite this software using [CITATION.cff](CITATION.cff), and cite every upstream resource or dataset used in your work.
