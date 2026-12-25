# Fungi’s Bio Break

**A provenance-first fungal, yeast, and bacterial data aggregation CLI and source atlas.**

Fungi’s Bio Break connects established biodiversity and bioinformatics resources instead of trying to replace them. It helps researchers discover records across taxonomy, strains, occurrences, genomes, proteins, structures, chemistry, traits, interactions, culture collections, and literature while retaining native identifiers, exact response snapshots, and per-source limitations.

[![Validation: 44 tests](https://img.shields.io/badge/tests-44_passed-brightgreen.svg)](docs/VALIDATION.md)
[![License: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-green.svg)](pyproject.toml)

## Why this exists

The hard problem is not a lack of databases. It is finding the right resource, preserving its provenance, and avoiding false joins between incompatible taxonomies, strains, and evidence types. This repository is therefore a **federated assertion collector**, not a new nomenclatural authority or a monolithic copied data lake.

- **Reuse before rebuild:** routes to GBIF, MycoBank, UNITE, FungiDB, SGD, PomBase, BacDive, GTDB, LPSN, BV-BRC, StrainInfo, BioGRID, IntAct, and other established resources.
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

# Discover bacterial and yeast resources
fbb sources list --organism bacteria
fbb sources list --organism yeast

# Existing fungal behavior remains the default
fbb resolve "Pleurotus ostreatus" --limit 3
fbb collect "Saccharomyces cerevisiae" --limit 5

# Bacterial lookup: GBIF scope is explicit; BacDive uses its own exact taxonomy route
fbb resolve "Escherichia coli" --gbif-kingdom Bacteria --limit 3
fbb collect "Escherichia coli" --sources bacdive,gbif,uniprot --gbif-kingdom Bacteria --limit 5

# Other implemented lookups
fbb compound "psilocybin"
fbb alphafold "<UNIPROT_ACCESSION>"
```

`--gbif-kingdom` affects **GBIF only**; it does not pretend to filter other sources. BacDive covers bacterial and archaeal strains and preserves the source’s native `domain`. Yeasts need no separate GBIF kingdom: use the default `Fungi` scope and the atlas’s `--organism yeast` filter for specialist routing.

Each query creates an isolated directory such as:

```text
runs/20261225T123000Z-a1b2c3d4/
├── manifest.json       # query, statuses, files, hashes, limitations
├── records.jsonl       # normalized source assertions
├── statuses.json       # success / empty / error and completeness per source
└── raw/                # exact JSON response bytes, content-addressed
    └── ...
```

Open **[the generated source atlas](docs/SOURCES.md)** directly, or regenerate it after editing the YAML with `python scripts/generate_atlas.py`.

## Executable coverage

| Source | Operation | What it returns | Important boundary |
|---|---|---|---|
| GBIF | `resolve`, `collect` | Kingdom-scoped name match and bounded occurrence records | Fungi is the default; Bacteria/Archaea require `--gbif-kingdom`; matches are candidates, not universal decisions |
| NCBI Taxonomy | `resolve` | Exact scientific-name lookup and native taxon IDs | NCBI and GBIF matches are not silently merged |
| BacDive | `collect --sources bacdive` | Exact taxonomy-to-ID lookup and full nested bacterial/archaeal strain records | Partial pages or missing IDs set `complete=false`; empty sections are not negative findings |
| UniProtKB | `collect` | Protein records associated by UniProt with the source organism | Entry coverage and annotation quality vary |
| Europe PMC | `collect` | Literature metadata from a bounded phrase search | A search hit does not establish a biological relationship |
| RCSB PDB | `collect` | Experimental structure entries matching source-organism criteria | Inspect entity metadata before assigning every chain to the taxon |
| PubChem | `compound` | Name/synonym-based compound identity and selected properties | Organism origin or bioactivity is not inferred |
| AlphaFold DB | `alphafold` | Predicted-model metadata by UniProt accession | Predictions require confidence inspection; they are not experimental structures |

Set an upper bound on runtime and scope with `--limit` (1–300). Several APIs have a lower per-request cap of 100, which is disclosed in the run status. BacDive follows enough 100-ID taxonomy pages and 100-record fetch batches to satisfy the requested bound. Other adapters remain bounded first-page queries. No connector retrieves a complete database export; use upstream versioned downloads for research-scale data.

`complete=true` means the requested bounded operation finished, not that the upstream database was exhaustively crawled. BacDive sets `complete=false` when it detects an unfinished lookup, contradictory counts, or missing requested records, even if partial records were normalized. PubChem lookup accepts compound names or synonyms, not CID/InChIKey namespaces.

### Optional NCBI configuration

NCBI requests work without credentials, but an email and API key can be supplied through the environment when appropriate:

```bash
export NCBI_EMAIL="you@example.org"
export NCBI_API_KEY="<your-key>"   # optional; never commit this value
```

## Source atlas

`registry/sources.yaml` is the canonical registry, with **75 reviewed resources** in this release. It covers established resources across:

- fungal, yeast, bacterial, archaeal, and cross-organism taxonomy and nomenclature;
- strains, deposits, cultivation media, occurrences, specimens, citizen science, and images;
- ITS and rRNA references, environmental DNA, metagenomics, traits, and ecological interactions;
- genomes, annotations, expression, orthology, proteins, structures, and molecular interactions;
- enzymes, metabolites, compounds, AMR, virulence factors, and pathogen–host interactions;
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

Unit tests use mocked HTTP transport and never require live APIs. Optional CI and scheduled smoke definitions are provided in `automation/`; to activate them on GitHub, copy them to `.github/workflows/`. The smoke workflow exercises a small real lookup and uploads its run manifest as evidence.

## What “ultimate” means here

Breadth comes from the source ecosystem; reliability comes from explicit boundaries. This release does **not** claim to enumerate every bacterium or yeast, download every record, reconcile taxonomies automatically, clear every upstream license, or experimentally validate biological assertions. The next capabilities are organized as evidence-gated waves in **[the roadmap](docs/ROADMAP.md)**.

## Contributing

Connector and atlas contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md). New adapters need official endpoint documentation, bounded queries, raw capture, explicit error states, offline fixtures, and tests that prevent unsupported biological joins. Do not scrape around authentication or access controls.

## License and citation

Original code is released under the [MIT License](LICENSE). Upstream data retain their original rights and attribution requirements; the software license does not relicense source data. Cite this software using [CITATION.cff](CITATION.cff), and cite every upstream resource or dataset used in your work.
