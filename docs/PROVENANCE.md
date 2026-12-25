# Provenance, evidence, and reuse

## Status vocabulary

- `success`: at least one source record was returned and normalized.
- `empty`: the request succeeded but yielded no normalized records.
- `error`: timeout, HTTP error, invalid response, unsupported operation, or adapter failure.
- `not_verified`: a source or claim has not been checked; registry-only resources fall into this category until reviewed for a specific release.

None of these states is a biological conclusion. In particular, `empty` may reflect indexing, synonyms, spelling, filters, pagination, access controls, or upstream coverage. `complete=true` means the requested bounded operation finished; it does not mean the upstream database was exhaustively crawled. `complete=false` means the adapter detected a shortfall, such as unfetched BacDive IDs or an incomplete taxonomy lookup, even when partial records were normalized successfully.

## Raw snapshots

For each response passed to raw capture, the CLI stores `response.content` bytes under `raw/<source>/`, records byte length and SHA-256 in `manifest.json`, and points normalized records to that file. These are the bytes after HTTP content decoding; no claim is made about compressed wire bytes. Unique content is deduplicated by hash, while `retrieval_events` preserves every request event, HTTP status, media type, retrieval time, and available ETag/Last-Modified values. Raw API snapshots are not a substitute for versioned database releases.

Common credentials and contact parameters (`api_key`, tokens, authorization/cookie fields, email, and mailto) are redacted from persisted URLs and query metadata. Authorization headers and cookies are never written. Review raw responses and any unusual signed parameters before sharing a run.

## Normalized assertions

`records.jsonl` contains one schema-versioned JSON object per line and conforms to `schemas/assertion-record.schema.json`. The original source identifier is always kept separately from the local namespaced key. Source-specific attributes are intentionally not flattened into a lowest-common-denominator schema. Tests validate both the Pydantic model and the exported JSON Schema with an independent validator.

## Query boundaries

Most adapters retrieve bounded first pages. BacDive follows enough 100-ID taxonomy pages and 100-record fetch batches to satisfy the requested limit, up to the global maximum of 300 records. Its `message` and normalized `lookup` metadata distinguish the upstream match total, selected IDs, pages fetched, whether pagination was exhausted, missing fetch IDs, and bounded-operation completeness. Other `message` fields may also report an upstream total, but that total is not the number downloaded. For research-scale exports, use the source's official bulk download or workflow service, record the release/version, and validate checksums.

## Rights and attribution

The repository's MIT license covers original software only. It does not relicense upstream names, abstracts, images, sequences, trait tables, compound annotations, or other data. `registry/sources.yaml` distinguishes verified license statements from entries that still require release-specific review. Preserve upstream attribution, dataset citations, license choices, and noncommercial restrictions where present.

## Recommended citation practice

1. Cite Fungi's Bio Break using `CITATION.cff` when the software contributed to the work.
2. Cite each upstream resource and the specific release or accession used.
3. For GBIF downloads, use the dataset/download citation supplied by GBIF; do not replace it with a generic GBIF citation.
4. For literature, use the article DOI/PMID and distinguish abstract-only review from full-text verification.
5. For BacDive, cite the strain record DOI and current resource paper; for GTDB, pin the release; for LPSN, include the access date; for PomBase, include the monthly release; for strain and interaction resources, retain native versioned record identifiers.
6. Include the run manifest or its run ID, query, retrieval timestamps, and hashes in supplementary materials.

## Human review triggers

Stop and inspect original records before analysis when taxon matches disagree, confidence is low, names are unresolved, the requested taxon rank differs from the returned rank, coordinate or sample metadata are missing, a model is predicted rather than experimental, or a license field is unverified.
