# Pharmaceutical & Microbial Research Data Sources

`registry/sources.yaml` catalogs **121 reviewed biological, chemical, clinical, and regulatory data sources**, of which **25 are executable zero-auth connectors** (see the full generated table in [`docs/SOURCES.md`](SOURCES.md)).

## Clinical, Terminology, Literature, & Regulatory Connectors (`v0.6.0`)

| Source ID | Authority & Endpoint | Connector Mode | License & `--commercial-safe` | Key Provenance & Temporal Capabilities |
|---|---|---|---|---|
| `clinicaltrials-gov` | NLM ClinicalTrials.gov REST API v2 (`/api/v2/studies`) | `live` (`lookup`, `collect`) | U.S. Public Domain (**Yes**) | Captures `studyFirstPostDate`, `resultsFirstPostDate`, `lastUpdatePostDate`, `ACTUAL` vs `ESTIMATED` enrollment, `whyStopped`, arms, primary/secondary outcomes, and eligibility |
| `openfda` | U.S. FDA openFDA (`drug/drugsfda.json`, `label.json`, `enforcement.json`) | `lookup` | CC0 1.0 / Public Domain (**Yes**) | Captures CDER NDA/ANDA approvals, CDER/CBER SPL labels, and Module 3 CMC manufacturing recalls/enforcement (gracefully capturing HTTP 404 `NOT_FOUND` as `0` records) |
| `dailymed` | NLM DailyMed SPL REST v2 (`/services/v2/spls`) | `lookup` | U.S. Public Domain (**Yes**) | Captures versioned Structured Product Labeling (`setid`, `spl_version`, `published_date`), essential for CBER-regulated Live Biotherapeutic Products (e.g. `Vowst` / `SER-109`) |
| `rxnorm` | NLM RxNav REST (`/REST/rxcui.json`, `/allProperties.json?prop=all`) | `lookup` | NLM RxNorm Open / UMLS Sab terms vary (Filtered in strict commercial mode) | Deterministic generic, salt, brand, and clinical drug `RxCUI` normalization plus ATC/UNII cross-codes |
| `pubmed` | NCBI Entrez E-utilities (`esearch.fcgi` + `esummary.fcgi`) | `live` (`lookup`, `collect`) | Citations open; abstracts/PMC vary (Filtered in strict commercial mode) | Captures `pmid`, `pmcid`, `doi`, `pubtype`, inline `NCT` links, and MEDLINE `Retracted Publication` flags |
| `crossref` | Crossref Works REST API (`/works`) | `live` (`lookup`, `collect`) | Crossref metadata open; abstracts retain publisher rights | Captures `DOI`, `published` date parts, `update-to` / `relation` retraction & correction notices, and `funder` disclosures |

## Preclinical Fungal & Bacterial Lineage Connectors (`v0.1.0–v0.5.0`, Retained)

- **Taxonomy & Strain Identity:** `gbif`, `ncbi-taxonomy`, `checklistbank`, `global-names-verifier`, `bacdive`, `straininfo`, `mediadive`.
- **Proteins, Domains, & 3D Structures:** `uniprot`, `interpro`, `rcsb-pdb`, `alphafold-db`.
- **Natural-Product & Medicinal Chemistry:** `pubchem` (name, `CID`, `InChIKey`), `chembl` (molecules, targets, MIC/IC50 bioactivities), `chebi`.
- **Open Scholarly & Model Provenance:** `europe-pmc`, `openalex`, `huggingface-hub`.
- **Cataloged Bulk & Regulatory Archives:** `aact` (monthly historical `ClinicalTrials.gov` relational snapshots), `fda-orange-book`, `fda-crl-archive` (FDA Complete Response Letters), `npatlas`, `mibig`, `antismash-db`, `fungamr`, `who-fppl`, `card`.

## Connector Reliability & Fault Isolation

Every executable connector inherits `BaseConnector` (`src/fungis_bio_break/connectors/base.py`):
- Bounded `--limit` pagination and automatic `Retry-After` / exponential backoff on HTTP `429, 500, 502, 503, 504` and `httpx.TransportError`.
- Automatic query/URL credential and email redaction (`sanitize_query`, `sanitize_url`).
- Exact decoded HTTP response bytes written to `raw/<source>/` with SHA-256 checksums before parsing; a failed connector is isolated in `statuses.json` and never corrupts previously collected Bronze or Silver evidence.
