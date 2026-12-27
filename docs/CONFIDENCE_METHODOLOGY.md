# Deterministic Biostatistics & 7-Dimension Bayesian Confidence Methodology

## 1. Deterministic Biostatistics Engine (`pharma/stats.py`)

All numerical test statistics, effect sizes, confidence intervals, multiplicity adjustments, and meta-analyses execute deterministically without LLM arithmetic:
- **Binary 2x2 Endpoints (`analyze_binary_arms`):** Computes ARR ($p_T - p_C$) with unpooled Wald/Newcombe 95% CIs, RR, RRR ($1 - \text{RR}$), OR with log-scale 95% CIs (applying Haldane-Anscombe $+0.5$ continuity correction only on zero-count cells), NNT ($1 / |\text{ARR}|$), two-sided pooled $z$-test $p$-values, normal-approximation statistical power ($\alpha = 0.05$), arm-specific missing-data percentages, and differential discontinuation alerts ($\ge 10\%$).
- **Continuous & Time-to-Event Endpoints:** `analyze_continuous_arms()` computes mean differences, Cohen's $d$, and small-sample bias-corrected Hedges' $g$ ($J = 1 - \frac{3}{4\text{df} - 1}$); `analyze_hazard_ratio()` inverts reported HR 95% CIs to $\text{SE}(\log \text{HR})$ and computes Schoenfeld event power.
- **Multiplicity & Subgroups:** `adjust_p_values()` supports Bonferroni, Holm step-down, and Benjamini-Hochberg FDR; `subgroup_interaction_test()` computes the Altman-Bland interaction $z$-statistic.
- **Random-Effects Meta-Analysis (`random_effects_meta_analysis`):** Computes Cochran's $Q$, $\chi^2$ heterogeneity $p$-values via regularized incomplete gamma (`chi2_sf`), $I^2$, DerSimonian-Laird between-study variance $\tau^2$, fixed- and random-effects pooled estimates, and leave-one-out sensitivity estimates. Pooling fails closed by default if studies share a `study_family_id` or differ in `endpoint_tier`, `endpoint_name`, `population_key`, `unit`, or `timepoint`.

## 2. Seven-Dimension Uncollapsed Bayesian Confidence Engine (`pharma/bayesian.py`)

`estimate_bayesian_confidence()` maintains **seven strictly separate posterior distributions** (never averaged or collapsed into a composite score):
1. `scientific_evidence_strength` — Independent deduplicated study families and verified microbial/target lineage.
2. `clinical_endpoint_success_prob` — Domain- and stage-conditioned Beta-Binomial posterior (`HISTORICAL_STAGE_PRIORS` across `infectious_antimicrobial`, `live_biotherapeutic`, `cns_psychiatry`, `immunology_transplant`, and `general_pharmaceutical`).
3. `meaningful_benefit_prob` — Posterior exceedance probability $P(\theta > \text{MCID}) = 1 - I_{\text{MCID}}(\alpha_{\text{post}}, \beta_{\text{post}})$.
4. `stage_transition_prob` — Development-stage advancement posterior incorporating enrollment/commercial attrition (`F04`, `F07`).
5. `regulatory_outcome_prob` — Marketing-approval posterior explicitly incorporating Module 3 CMC recalls (`F08`) and Complete Response Letter (`F09`) penalties separately from target efficacy.
6. `evidence_completeness` — Documentation coverage posterior decoupled from therapeutic efficacy.
7. `prediction_reliability` — Calibration reliability governed by Effective Sample Size ($\text{ESS} = \alpha + \beta$), pending trials (`U01`), and **Box's (1980) prior-data conflict $p$-value** (`box_prior_data_conflict_p`).

### Abstention, Historical Discounting, & Stability Scenarios

- **Explicit Abstention:** When zero primary evidence records exist at `prediction_cutoff`, efficacy and regulatory dimensions set `abstained=True` and `posterior_mean=None` rather than emitting an ungrounded number, and `uses_llm_self_reported_confidence` is fixed to `False`.
- **Power-Prior Discounting:** Borrowed historical observations are down-weighted by $\alpha_0 \in [0, 1]$ (`historical_discount_alpha`, default `0.35`).
- **Seven Required Sensitivity Scenarios:** Every assessment evaluates `current_evidence_only`, `comparable_historical_evidence`, `conservative_assumptions`, `exclude_most_influential_study`, `adverse_missing_data_tipping_point`, `independent_replication_only`, and `include_documented_negative_evidence`.
