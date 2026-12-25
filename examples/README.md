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

## Collect a bacterial strain and occurrence

```bash
fbb collect "Escherichia coli" \
  --sources bacdive,gbif,uniprot \
  --gbif-kingdom Bacteria \
  --limit 3
```

BacDive preserves the complete nested strain record and reports whether its bounded lookup/fetch finished. `--gbif-kingdom` scopes only GBIF; it is not a cross-connector filter. Inspect `statuses.json` and each BacDive record's `attributes.lookup` metadata before treating results as complete.

## Route to yeast specialists

```bash
fbb sources list --organism yeast
fbb collect "Saccharomyces cerevisiae" --sources gbif,uniprot --limit 3
```

Yeasts are fungi, so the default GBIF Fungi scope remains appropriate. Use the atlas to reach SGD, PomBase, CGD, JaponicusDB, YEASTRACT+, and other specialist resources rather than expecting one general connector to replace their curation.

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
