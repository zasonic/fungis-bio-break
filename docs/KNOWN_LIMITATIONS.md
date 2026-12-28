# Known Limitations & Scientific Boundaries (`v0.8.0`)

1. **FDA Complete Response Letter (CRL) Public Transparency Coverage:**
   - Although `fda-crl-archive` (`api.fda.gov/transparency/crl.json`) is live and automatically tags eCTD Module 3/4/5 deficiencies (verified live on `Sirolimus` and `Daptomycin`), the U.S. FDA Transparency CRL archive does not index every unapproved drug CRL immediately upon issuance. Programs without a published CRL in the archive (e.g., `Olorofim` under `--limit 5`) remain classified strictly from visible trials/publications (`S02, S04`) rather than fabricating an `F09`.
2. **Bounded Live Sweeps vs. Full Historical Bulk Exports:**
   - Default live `--limit 5` queries keep runtime fast for interactive research and CI smoke checks. Full historical recall across tens of thousands of trials and drug patents/exclusivities requires importing bulk `AACT` snapshots (`fbb pharma import-aact`) and `FDA Orange Book` archives (`fbb pharma import-orange-book`).
3. **Feed Discovery vs. Preprint API Latency:**
   - `registry/feeds.yaml` includes `11` verified zero-auth RSS 2.0, Atom 1.0, and REST delta endpoints (`ClinicalTrials.gov`, `DailyMed`, `FDA Drugs/Recalls/MedWatch/Press`, `openFDA CRL`, and `Europe PMC` preprints via `FIRST_PDATE`). Direct `api.biorxiv.org` endpoints exhibited frequent timeouts during live probing and were intentionally excluded; preprints are covered reliably via `europe-pmc-microbial-pharma-delta`.
4. **CPU-Only Default Host vs. `29B–35B` Generative Medical LLMs:**
   - In CPU-only environments (`4 vCPU`, `15 GiB RAM`), `29.6B–35.1B` generative checkpoints (`BioGravity-Inst`, `MedResearcher-R1-32B`, `ClinSeek-35B-A3B`) are registered and SHA-verified but require either an attached self-hosted `vLLM` GPU worker or a >=22 GiB RAM `llama.cpp` quantized GGUF server for live generative token streaming. Core operation remains 100% functional offline via deterministic extraction/math and `<500M` CPU encoders.
5. **Historical Pretraining Memorization on Retroactive Backtests:**
   - Open-weight biomedical models released in `2025–2026` have pretraining cutoffs post-dating historical `2017–2024` clinical trials. `check_model_memorization_risk()` flags any historical backtest where `prediction_cutoff < model.knowledge_cutoff`, and genuine prospective forecasting (`prediction_cutoff >= today`) remains the gold standard.
6. **Licensed Clinical Terminologies & Proprietary AI APIs Excluded:**
   - Proprietary or UMLS-gated vocabularies (`MedDRA`, `SNOMED CT`, non-public `UMLS` SABs) and proprietary LLM APIs are never bundled or required. Public zero-auth connectors use `RxNorm` (`RxNav`), `ChEBI`, `ChEMBL`, and `MeSH` metadata.
7. **Conjugate / Empirical-Bayes Approximation vs. Full MCMC Sampling:**
   - `pharma/bayesian.py` uses exact analytical regularized incomplete beta posteriors, power-prior discounting, and Beta-Binomial predictive distributions so every 7D assessment runs deterministically in milliseconds without requiring multi-gigabyte `PyMC`/`Stan` C++ toolchains in core installs. Full hierarchical MCMC models remain an optional future extension under `[pharma]`.
