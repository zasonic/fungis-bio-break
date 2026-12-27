# Multidimensional Study Similarity Methodology

`src/fungis_bio_break/pharma/similarity.py` compares clinical studies and historical pharmaceutical programs across **13 separate, explainable dimensions** with versioned weight profiles (`WEIGHT_PROFILES["v1.0-clinical-borrowing"]`).

## Thirteen Evaluated Similarity Dimensions

| # | Dimension | Distance / Similarity Function | Default Weight |
|---|---|---|---|
| 1 | `disease_classification` | Jaccard overlap over normalized indication tokens | `1.2` |
| 2 | `clinical_study_population` | 1D empirical Wasserstein-1 similarity `1 / (1 + W_1 / 25)` when age distributions exist; Jaccard eligibility fallback | `1.2` |
| 3 | `disease_severity` | Severity-marker Jaccard (`severe`, `refractory`, `recurrent`, `invasive`, `moderate`, `mild`) | `1.0` |
| 4 | `clinical_endpoint_definitions` | TF-weighted Cosine similarity across prespecified primary outcome definitions | `1.5` |
| 5 | `comparator_characteristics` | Jaccard overlap across active/placebo control arm specifications | `1.1` |
| 6 | `background_treatment` | Jaccard overlap across concomitant standard-of-care regimens (`None` if unreported) | `0.8` |
| 7 | `study_duration` | Gower scaled numeric similarity `max(0, 1 - |d_1 - d_2| / 180)` over normalized follow-up days | `1.0` |
| 8 | `statistical_methodology` | Design-token Jaccard across randomization, masking, and analysis population (`ITT`/`mITT`) | `0.9` |
| 9 | `trial_phase` | Ordinal Gower similarity across Phase 1–4 ranks | `0.9` |
| 10 | `clinical_setting` | Token Jaccard over study setting and oversight structure | `0.7` |
| 11 | `published_therapeutic_mechanism` | Cosine similarity across biosynthetic scaffold, molecular target, and modality | `1.1` |
| 12 | `regulatory_context` | Regulatory center parity (`CDER` vs `CBER`) multiplied by 10-year exponential temporal decay | `0.8` |
| 13 | `evidence_quality` | Gower similarity over study quality & completeness indices | `0.8` |

## Handling Missing Data & Borrowing Exchangeability

- **Zero Silent Imputation:** Dimensions lacking primary data (`score=None`, `available=False`) are listed explicitly in `missing_dimensions` and reflected in `data_coverage` (available weight divided by total profile weight).
- **Separation of Retrieval Relevance vs. Statistical Borrowing:** `overall_contextual_similarity` ranks related studies for analyst inspection, whereas `borrowing_justified` requires simultaneously satisfying `data_coverage >= 0.75`, `disease_classification >= 0.55`, `clinical_endpoint_definitions >= 0.55`, and `clinical_study_population >= 0.45`. A high similarity score never represents therapeutic equivalence or a probability of clinical success.
