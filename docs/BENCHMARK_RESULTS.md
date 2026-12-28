# Live Fungal & Bacterial Pharmaceutical Benchmark Results (`v0.8.0`)

Executed live on `2026-12-28T01:38:28Z` (`cutoff_date = 2026-12-28`, `--limit 5` per connector query) across all **13 microbial pharmaceutical benchmark programs** defined in [`registry/pharma_benchmark.yaml`](../registry/pharma_benchmark.yaml) using zero-auth live upstream endpoints (`ClinicalTrials.gov API v2`, `openFDA`, `openFDA Transparency CRL Archive`, `DailyMed SPL v2`, `PubMed E-utilities efetch XML`, and `Crossref Works`).

## Reproducible Benchmark Command

```bash
fbb pharma benchmark \
  --limit 5 \
  --warehouse runs/pharma-benchmark/warehouse.sqlite \
  --output runs/pharma-benchmark/benchmark_report.json \
  --dashboard runs/pharma-benchmark/dashboard.html
```

## Live Primary-Source Measurements (13 Microbial Programs)

- **Programs Evaluated:** `13` (`7` fungal natural products/semisynthetics/antifungals, `6` bacterial natural products/semisynthetics/LBPs)
- **Missing or Pending Outcomes Classified as Failures:** **`0`** (`zero_missing_classified_as_failure = True`)
- **Post-Cutoff Temporal Leakage Violations:** **`0`** (`zero_temporal_leakage_after_filter = True`)

| Canonical Program (`drug_id`) | Microbial Modality & Producer / Target | Live `CT.gov` Slice | Live FDA + CRL Records | Live Pubs | Deduplicated Study Families | Outcome Codes | Failure Scope | Endpoint Success Mean | Regulatory Outcome Mean | eCTD Coverage | Adversarial Challenges |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Rezafungin** (`drug:rezafungin`) | Fungal semisynthetic (*Aspergillus nidulans*) | `10` | `3` | `5` | `15` | `S01..S05, U01, U05` | `NONE` | `0.8882` | `0.8990` | `0.9167` | `1` |
| **Ibrexafungerp** (`drug:ibrexafungerp`) | Fungal semisynthetic (*Hormonema*) | `8` | `2` | `6` | `14` | `S01..S05, F08, F04, U03` | `TRIAL_DESIGN` | `0.8924` | `0.7260` | `0.8611` | `2` |
| **Olorofim** (`drug:olorofim`) | Synthetic antifungal (*Aspergillus fumigatus*) | `5` | `0` | `5` | `10` | `S02, S04` | `NONE` | `0.7659` | `0.7218` | `0.7500` | `0` |
| **Fosmanogepix** (`drug:fosmanogepix`) | Synthetic antifungal (*Candidozyma auris*) | `8` | `0` | `5` | `13` | `S02, S04, U01` | `NONE` | `0.7798` | `0.7389` | `0.8333` | `0` |
| **Psilocybin** (`drug:psilocybin`) | Fungal natural product (*Psilocybe cubensis*) | `10` | `0` | `5` | `15` | `S02, S04, U01` | `NONE` | `0.6697` | `0.6212` | `0.8333` | `0` |
| **Cyclosporine** (`drug:cyclosporine`) | Fungal natural product (*Tolypocladium inflatum*) | `10` | `15` | `5` | `15` | `S01..S05, F01, F06, U01, F08, U05, U03` | `CMC_MANUFACTURING` | `0.7744` | `0.6354` | `0.8611` | `2` |
| **Lovastatin** (`drug:lovastatin`) | Fungal natural product (*Aspergillus terreus*) | `5` | `10` | `5` | `10` | `S01..S03, U01, F04, U03` | `TRIAL_DESIGN` | `0.7938` | `0.8226` | `0.8333` | `2` |
| **Sirolimus** (`drug:sirolimus`) | Bacterial natural product (*Streptomyces hygroscopicus*) | `10` | `13` | `5` | `15` | `S01..S04, U01, F09, F08, F02, F01, F04, U05, U03` | `TRIAL_DESIGN` | `0.6307` | `0.4564` | `0.8333` | `4` |
| **Daptomycin** (`drug:daptomycin`) | Bacterial natural product (*Streptomyces roseosporus*) | `5` | `19` | `5` | `10` | `S01..S03, U01, F08, F09, F02, F04, U03` | `TRIAL_DESIGN` | `0.8550` | `0.5418` | `0.7778` | `5` |
| **Surotomycin** (`drug:surotomycin`) | Bacterial semisynthetic (*Streptomyces roseosporus*) | `4` | `0` | `10` | `12` | `S02, S04, S01, F01, F06, F10, U03` | `CLINICAL_ENDPOINT` | `0.5563` | `0.5220` | `0.8333` | `0` |
| **Fecal microbiota spores, live-brpk / SER-109** (`drug:ser-109`) | Bacterial LBP (*Bacillota* spores / `Vowst`) | `4` | `2` (CBER SPL) | `8` | `12` | `S01, S02, S03, S04` | `NONE` | `0.9267` | `0.9313` | `0.9167` | `0` |
| **SER-287** (`drug:ser-287`) | Bacterial LBP (*Bacillota* spores) | `2` | `0` | `6` | `7` | `S02, S01, F02, U03` | `MOLECULE` | `0.3699` | `0.3238` | `0.7500` | `1` |
| **VE303** (`drug:ve303`) | Defined 8-strain *Clostridia* LBP | `4` | `0` | `8` | `11` | `S02, S04, U01` | `NONE` | `0.6425` | `0.5847` | `0.8333` | `0` |

## Improvements Verified Live (`v0.6.0` → `v0.8.0`)

1. **Automated Discordant Phase 3 Non-Inferiority Detection (`Surotomycin`):** In `v0.6.0` (`esummary` only), `Surotomycin` returned `S02, S04` (`ep=0.7500`, `reg=0.7023`). With `v0.7.0` deep `resultsSection.outcomeMeasuresModule` + `PubMed efetch` XML and `v0.8.0` deterministic NI margin CI evaluation, `Surotomycin` now surfaces **`S01, F01, F06, F10, U03`** (`failure_scope=CLINICAL_ENDPOINT`, `ep=0.5563`, `reg=0.5220`) directly from live primary sources.
2. **openFDA Lucene `OR` Encoding Fix:** Fixing `%2B` percent-encoding in `openfda.py` increased live FDA regulatory retrieval across approved programs (`Rezafungin`: `1 → 3`, `Ibrexafungerp`: `1 → 2`, `Cyclosporine`: `11 → 15`, `Lovastatin`: `8 → 10`, `Sirolimus`: `8 → 13`, `Daptomycin`: `14 → 19`, `SER-109`: `1 → 2`).
3. **Live FDA Complete Response Letters (`fda-crl-archive`):** Integrating `api.fda.gov/transparency/crl.json` automatically surfaced real CRL filings and eCTD deficiency categories on `Sirolimus` (`F09, F08, F02, F01`; `reg: 0.7916 → 0.4564`) and `Daptomycin` (`F09, F02`; `reg: 0.6460 → 0.5418`).
4. **Honest Remaining Gap (`Olorofim`):** `fda-crl-archive` returned `0` public records for `Olorofim` under `--limit 5` because the FDA transparency archive does not yet index every unapproved drug CRL immediately upon issuance; `Olorofim` therefore remains honestly classified as `S02, S04` rather than fabricating an `F09`.
