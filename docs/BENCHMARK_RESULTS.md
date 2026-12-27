# Live Fungal & Bacterial Pharmaceutical Benchmark Results (`v0.6.0`)

Executed live on `2026-12-27T11:27:54Z` (`cutoff_date = 2026-12-27`, `--limit 4` per connector query) across all **13 microbial pharmaceutical benchmark programs** defined in [`registry/pharma_benchmark.yaml`](../registry/pharma_benchmark.yaml) using zero-auth live upstream endpoints (`ClinicalTrials.gov API v2`, `openFDA`, `DailyMed SPL v2`, `PubMed E-utilities`, and `Crossref Works`).

## Reproducible Benchmark Command

```bash
fbb pharma benchmark \
  --limit 4 \
  --warehouse runs/pharma-benchmark/warehouse.sqlite \
  --output runs/pharma-benchmark/benchmark_report.json \
  --dashboard runs/pharma-benchmark/dashboard.html
```

## Live Primary-Source Measurements (13 Microbial Programs)

- **Programs Evaluated:** `13` (`7` fungal natural products/semisynthetics/antifungals, `6` bacterial natural products/semisynthetics/LBPs)
- **Missing or Pending Outcomes Classified as Failures:** **`0`** (`zero_missing_classified_as_failure = True`)
- **Post-Cutoff Temporal Leakage Violations:** **`0`** (`zero_temporal_leakage_after_filter = True`)

| Canonical Program (`drug_id`) | Microbial Modality & Producer / Target | Live `CT.gov` Slice | Live FDA Records | Live Pubs | Deduplicated Study Families | Outcome Codes | Endpoint Success Mean | Regulatory Outcome Mean | eCTD Coverage | Adversarial Challenges |
|---|---|---|---|---|---|---|---|---|---|---|
| **Rezafungin** (`drug:rezafungin`) | Fungal semisynthetic (*Aspergillus nidulans*) | `8` | `1` | `4` | `12` | `S01, S02, S03, S05, U01, U05` | `0.8838` | `0.8956` | `0.9167` | `1` |
| **Ibrexafungerp** (`drug:ibrexafungerp`) | Fungal semisynthetic (*Hormonema*) | `6` | `1` | `4` | `10` | `S02, S04, F08, F04, U03` | `0.8498` | `0.6355` | `0.8611` | `2` |
| **Olorofim** (`drug:olorofim`) | Synthetic antifungal (*Aspergillus fumigatus*) | `4` | `0` | `4` | `8` | `S02` | `0.7500` | `0.7023` | `0.7500` | `0` |
| **Fosmanogepix** (`drug:fosmanogepix`) | Synthetic antifungal (*Candidozyma auris*) | `6` | `0` | `4` | `10` | `S02, S04, U01` | `0.7500` | `0.7023` | `0.8333` | `0` |
| **Psilocybin** (`drug:psilocybin`) | Fungal natural product (*Psilocybe cubensis*) | `8` | `0` | `4` | `12` | `S02, S04, U01` | `0.6697` | `0.6212` | `0.7500` | `0` |
| **Cyclosporine** (`drug:cyclosporine`) | Fungal natural product (*Tolypocladium inflatum*) | `8` | `11` | `4` | `12` | `S01..S04, U01, F08, U05, U03` | `0.8790` | `0.6966` | `0.8611` | `3` |
| **Lovastatin** (`drug:lovastatin`) | Fungal natural product (*Aspergillus terreus*) | `4` | `8` | `4` | `8` | `S01, S02, S03, U01, F04, U03` | `0.7938` | `0.8226` | `0.8333` | `2` |
| **Sirolimus** (`drug:sirolimus`) | Bacterial natural product (*Streptomyces hygroscopicus*) | `8` | `8` | `4` | `12` | `S01..S04, U01, F04, U05, U03` | `0.7623` | `0.7916` | `0.8333` | `3` |
| **Daptomycin** (`drug:daptomycin`) | Bacterial natural product (*Streptomyces roseosporus*) | `4` | `14` | `4` | `8` | `S01..S03, U01, F08, F04, U03` | `0.8550` | `0.6460` | `0.7778` | `5` |
| **Surotomycin** (`drug:surotomycin`) | Bacterial semisynthetic (*Streptomyces roseosporus*) | `4` | `0` | `8` | `12` | `S02, S04` | `0.7500` | `0.7023` | `0.8333` | `0` |
| **Fecal microbiota spores, live-brpk / SER-109** (`drug:ser-109`) | Bacterial LBP (*Bacillota* spores / `Vowst`) | `4` | `1` (CBER SPL) | `7` | `11` | `S01, S02, S03, S04` | `0.9267` | `0.9313` | `0.9167` | `0` |
| **SER-287** (`drug:ser-287`) | Bacterial LBP (*Bacillota* spores) | `2` | `0` | `5` | `7` | `S02, F02, U03` | `0.2923` | `0.2449` | `0.7500` | `1` |
| **VE303** (`drug:ve303`) | Defined 8-strain *Clostridia* LBP | `4` | `0` | `6` | `10` | `S02, S04, U01` | `0.6425` | `0.5847` | `0.8333` | `0` |

## Honest Diagnostic Observations

1. **Cross-Code & CBER Resolution Succeeded Live:** `SER-109` (`0` trials under brand `Vowst`, `0` CDER `drugsfda` rows) automatically resolved `SER-109` trials alongside its CBER `DailyMed` SPL record (`1` FDA record, `0.9313` regulatory posterior).
2. **Uncollapsed CMC vs. Efficacy Separation Succeeded Live:** `Ibrexafungerp` captured its live `openFDA` beta-lactam cross-contamination recall (`F08`), lowering `regulatory_posterior_mean` (`0.6355`) relative to `endpoint_success_posterior_mean` (`0.8498`).
3. **Metadata-Sweep Sensitivity on Completed-but-Failed Trials:** Under `--limit 4` title/summary sweeps without full-text abstract or `resultsSection` statistical p-value parsing, trials marked `COMPLETED` on `ClinicalTrials.gov` (such as `Surotomycin` `NCT01598311`) register `S02` (stage completed) unless a negative abstract/title phrase (`did not meet`, `failed to demonstrate non-inferiority`) or CRL text is present in the retrieved slice. Expanding `PubMed` `efetch` abstract XML and `ClinicalTrials.gov` `resultsSection.outcomeMeasuresModule` parsing is tracked as the top Milestone 1→2 accuracy upgrade.
