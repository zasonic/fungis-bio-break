# Pharmaceutical & Microbial Research Data Sources

`registry/sources.yaml` catalogs **121 reviewed biological, chemical, clinical, and regulatory data sources**, of which **26 are executable zero-auth connectors**, paired with **7 checksum-verified download recipes** (`registry/recipes.yaml`) and **11 zero-auth incremental RSS/Atom/REST delta feeds** (`registry/feeds.yaml`) — see the full generated table in [`docs/SOURCES.md`](SOURCES.md).

## Clinical, Terminology, Literature, & Regulatory Connectors (`v0.6.0–v0.8.0`)

| Source ID | Authority & Endpoint | Connector Mode | License & `--commercial-safe` | Key Provenance & Temporal Capabilities |
|---|---|---|---|---|
| `clinicaltrials-gov` | NLM ClinicalTrials.gov REST API v2 (`/api/v2/studies`) | `live` (`lookup`, `collect`) | U.S. Public Domain (**Yes**) | Captures `studyFirstPostDate`, `resultsFirstPostDate`, `lastUpdatePostDate`, `ACTUAL` vs `ESTIMATED` enrollment, `whyStopped`, arms, `resultsSection.outcomeMeasuresModule` arm denominators/p-values, and SAE summaries |
| `openfda` | U.S. FDA openFDA (`drug/drugsfda.json`, `label.json`, `enforcement.json`) | `lookup` | CC0 1.0 / Public Domain (**Yes**) | Uses Lucene ` OR ` query encoding; captures CDER NDA/ANDA approvals, CDER/CBER SPL labels, and Module 3 CMC manufacturing recalls/enforcement (gracefully capturing HTTP 404 `NOT_FOUND` as `0` records) |
| `fda-crl-archive` | U.S. FDA Transparency CRL API (`api.fda.gov/transparency/crl.json`) | `lookup` | Public Domain (**Yes**) | Retrieves publicly disclosed FDA Complete Response Letters, normalizes `MM/DD/YYYY` letter dates to ISO-8601, and tags eCTD Module 3/4/5 deficiency categories |
| `dailymed` | NLM DailyMed SPL REST v2 (`/services/v2/spls`) | `lookup` | U.S. Public Domain (**Yes**) | Captures versioned Structured Product Labeling (`setid`, `spl_version`, `published_date`), essential for CBER-regulated Live Biotherapeutic Products (e.g. `Vowst` / `SER-109`) |
| `rxnorm` | NLM RxNav REST (`/REST/rxcui.json`, `/allProperties.json?prop=all`) | `lookup` | NLM RxNorm Open / UMLS Sab terms vary (Filtered in strict commercial mode) | Deterministic generic, salt, brand, and clinical drug `RxCUI` normalization plus ATC/UNII cross-codes |
| `pubmed` | NCBI Entrez E-utilities (`esearch.fcgi` + `esummary.fcgi` + `efetch.fcgi` XML) | `live` (`lookup`, `collect`) | Citations open; abstracts/PMC vary (Filtered in strict commercial mode) | Captures `pmid`, `pmcid`, `doi`, structured XML abstracts, `<DataBankList>` `NCT` links, MeSH/chemicals, grants, and MEDLINE `Retracted Publication` flags |
| `crossref` | Crossref Works REST API (`/works`) | `live` (`lookup`, `collect`) | Crossref metadata open; abstracts retain publisher rights | Captures `DOI`, `published` date parts, `update-to` / `relation` retraction & correction notices, and `funder` disclosures |

## Live RSS 2.0, Atom 1.0, & Incremental REST Delta Feeds (`registry/feeds.yaml`)

- **Clinical Trials:** `ctgov-antifungal-rss`, `ctgov-antibacterial-rss`, `ctgov-microbiome-lbp-rss`, `ctgov-delta-api`.
- **FDA & DailyMed Regulatory:** `dailymed-spl-rss`, `fda-drugs-whats-new-rss`, `fda-recalls-rss`, `fda-medwatch-rss`, `fda-press-releases-rss`, `openfda-crl-delta-api`.
- **Literature & Preprints:** `europe-pmc-microbial-pharma-delta` (cursor-paginated `FIRST_PDATE` window covering peer-reviewed articles and `SRC:PPR` preprints).
- **Zero-Hardcode Ad-Hoc Feeds:** `fbb feeds crawl --url <RSS/Atom URL> --topic <query> --since YYYY-MM-DD` ingests arbitrary upstream feeds without modifying YAML registries.

## Bulk Regulatory & Clinical Snapshot Recipes (`registry/recipes.yaml`)

- `fda-orange-book-zip` (`https://www.fda.gov/media/76860/download`) — tilde-delimited (`~`) `products.txt`, `patent.txt`, and `exclusivity.txt`, loaded via `fbb pharma import-orange-book`.
- Plus retained biodiversity, fungal/yeast phenotype, and prokaryotic trait recipes (`madin-traits-v1`, `sdd-zenodo-2026`, `species-fungorum-gbif-eml`, `fypo-obo`, etc.).

## Preclinical Fungal & Bacterial Lineage Connectors (`v0.1.0–v0.5.0`, Retained)

- **Taxonomy & Strain Identity:** `gbif`, `ncbi-taxonomy`, `checklistbank`, `global-names-verifier`, `bacdive`, `straininfo`, `mediadive`.
- **Proteins, Domains, & 3D Structures:** `uniprot`, `interpro`, `rcsb-pdb`, `alphafold-db`.
- **Natural-Product & Medicinal Chemistry:** `pubchem` (name, `CID`, `InChIKey`), `chembl` (molecules, targets, MIC/IC50 bioactivities), `chebi`.
- **Open Scholarly & Model Provenance:** `europe-pmc`, `openalex`, `huggingface-hub`.
