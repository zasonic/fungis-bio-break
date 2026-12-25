# Example workflows

Run these from the repository root after `python -m pip install .`.

## Compare candidate taxon matches

```bash
fbb resolve "Pleurotus ostreatus" --sources gbif,ncbi-taxonomy --limit 3
```

Inspect `records.jsonl`: both matches may be useful, but neither is promoted to a universal identifier.

## Collect a bounded multimodal slice

```bash
fbb collect "Pleurotus ostreatus" \
  --sources gbif,uniprot,europe-pmc,rcsb-pdb \
  --limit 5
```

Review `statuses.json` before interpreting counts. An upstream error or empty result is not biological absence.

## Resolve chemistry separately from biological origin

```bash
fbb compound "psilocybin"
```

The result identifies a compound. It does not assert that every queried fungus produces it.

## Retrieve a predicted structure by accession

```bash
fbb alphafold "<UNIPROT_ACCESSION>"
```

Use a UniProt accession returned by a reviewed protein query. Inspect confidence and version metadata before structural interpretation.

## Preserve a run for audit

Keep the complete run directory, including raw responses and manifest. Cite upstream resources and release/accession identifiers in addition to this software. Do not redistribute raw records until their source-specific rights have been checked.
