# Fungi’s Bio Break

**A provenance-first, multimodal fungal data aggregation CLI and source atlas.**

Fungi’s Bio Break connects established mycology and bioinformatics resources instead of trying to replace them. It helps researchers discover records across taxonomy, occurrences, genomes, proteins, structures, chemistry, traits, interactions, culture collections, and literature while retaining native identifiers, exact response snapshots, and per-source limitations.

[![Validation: 25 tests](https://img.shields.io/badge/tests-25_passed-brightgreen.svg)](docs/VALIDATION.md)
[![License: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-green.svg)](pyproject.toml)

## Why this exists

The hard problem is not a lack of fungal databases. It is finding the right resource, preserving its provenance, and avoiding false joins between incompatible taxonomies and evidence types. This repository is therefore a **federated assertion collector**, not a new authority on fungal names or a monolithic copied data lake.

- **Reuse before rebuild:** routes to GBIF, MycoBank, Species Fungorum, UNITE, FungiDB, MycoCosm, Ensembl Fungi, FungalTraits, GlobalFungi, NCBI, UniProt, and other established resources.
- **Evidence over false certainty:** source disagreement, empty responses, and failures remain visible.
- **No invented biological links:** a literature keyword hit is not an organism association; a compound lookup is not evidence of fungal origin.
- **Reproducible small queries:** raw JSON, SHA-256 hashes, request URLs, timestamps, normalized JSONL, and run manifests.
- **Reviewed source atlas:** machine-readable routing metadata with access, authentication, identifiers, connector status, and rights caveats.

## Quick start

```bash
git clone https://github.com/zasonic/fungis-bio-break.git
cd fungis-bio-break
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'

fbb sources list --connector live
fbb resolve "Pleurotus ostreatus" --limit 3
fbb collect "Pleurotus ostreatus" --limit 5
fbb compound "psilocybin"
fbb alphafold "<UNIPROT_ACCESSION>"
```

Each query creates an isolated directory such as:

```text
runs/20261225T123000Z-a1b2c3d4/
├── manifest.json       # query, statuses, files, hashes, limitations
├── records.jsonl       # normalized source assertions
├── statuses.json       # success / empty / error per source
└── raw/                # exact JSON response bytes, content-addressed
    └── ...
```

Open **[the generated source atlas](docs/SOURCES.md)** directly, or regenerate it after editing the YAML with `python scripts/generate_atlas.py`.

## Executable coverage

| Source | Operation | What it returns | Important boundary |
|---|---|---|---|
| GBIF | `resolve`, `collect` | Fungal name match and bounded occurrence records | GBIF matches are candidates, not universal taxonomic decisions |
| NCBI Taxonomy | `resolve` | Exact scientific-name lookup and native taxon IDs | NCBI and GBIF matches are not silently merged |
| UniProtKB | `collect` | Protein records associated by UniProt with the source organism | Entry coverage and annotation quality vary |
| Europe PMC | `collect` | Literature metadata from a bounded phrase search | A search hit does not establish a biological relationship |
| RCSB PDB | `collect` | Experimental structure entries matching source-organism criteria | Inspect entity metadata before assigning every chain to the taxon |
| PubChem | `compound` | Name/synonym-based compound identity and selected properties | Fungal origin or bioactivity is not inferred |
| AlphaFold DB | `alphafold` | Predicted-model metadata by UniProt accession | Predictions require confidence inspection; they are not experimental structures |

Set an upper bound on runtime and scope with `--limit` (1–300). Several APIs have a lower per-request cap of 100, which is disclosed in the run status; the first release does not pretend to paginate those requests automatically. It retrieves bounded responses, not complete database exports. Use upstream versioned downloads for research-scale data. PubChem lookup currently accepts compound names or synonyms, not CID/InChIKey namespaces.

### Optional NCBI configuration

NCBI requests work without credentials, but an email and API key can be supplied through the environment when appropriate:

```bash
export NCBI_EMAIL="you@example.org"
export NCBI_API_KEY="<your-key>"   # optional; never commit this value
```

## Source atlas

`registry/sources.yaml` is the canonical registry, with **57 reviewed resources** at the initial release. It covers established resources across:

- taxonomy, nomenclature, and name resolution;
- occurrences, specimens, citizen science, and images;
- ITS barcodes, environmental DNA, traits, and ecological interactions;
- genomes, annotations, expression, proteins, and structures;
- enzymes, metabolites, compounds, and pathogen–host interactions;
- culture collections, literature, and cross-resource identifier services.

Entries marked `download-only` or `registry-only` are not represented as working connectors. Rights marked for verification must be checked against the exact upstream release before reuse or redistribution.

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

Breadth comes from the source ecosystem; reliability comes from explicit boundaries. The first release does **not** claim complete coverage, automatic taxonomy reconciliation, bulk sequence analysis, license clearance, or experimental validation. The next capabilities are organized as evidence-gated waves in **[the roadmap](docs/ROADMAP.md)**.

## Contributing

Connector and atlas contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md). New adapters need official endpoint documentation, bounded queries, raw capture, explicit error states, offline fixtures, and tests that prevent unsupported biological joins. Do not scrape around authentication or access controls.

## License and citation

Original code is released under the [MIT License](LICENSE). Upstream data retain their original rights and attribution requirements; the software license does not relicense source data. Cite this software using [CITATION.cff](CITATION.cff), and cite every upstream resource or dataset used in your work.
