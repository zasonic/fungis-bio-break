"""Deterministic Biostatistics & Meta-Analysis Engine (Section 15).

Implements exact analytical frequentist and meta-analytic calculations without relying on
language models for arithmetic. Blocks pooling across incompatible clinical endpoints,
populations, units, observation periods, endpoint tiers, or shared patient cohorts.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import Field

from fungis_bio_break.models import StrictModel


class BinaryArmStatsReport(StrictModel):
    treatment_events: int
    treatment_n: int
    control_events: int
    control_n: int
    treatment_risk: float
    control_risk: float
    absolute_risk_reduction: float = Field(description="p_treat - p_ctrl (positive favors higher response)")
    arr_ci_95: tuple[float, float]
    relative_risk: float
    rr_ci_95: tuple[float, float]
    relative_risk_reduction: float
    odds_ratio: float
    or_ci_95: tuple[float, float]
    number_needed_to_treat: float | None = Field(description="1 / |ARR|, None if ARR == 0")
    p_value_two_sided: float
    achieved_power_alpha_05: float
    missing_data_pct_treatment: float
    missing_data_pct_control: float
    differential_discontinuation_pct: float
    assumptions: list[str]
    warnings: list[str]


class ContinuousArmStatsReport(StrictModel):
    mean_difference: float
    md_ci_95: tuple[float, float]
    cohens_d: float
    hedges_g: float
    hedges_g_ci_95: tuple[float, float]
    p_value_two_sided: float
    assumptions: list[str]


class HazardRatioReport(StrictModel):
    hazard_ratio: float
    hr_ci_95: tuple[float, float]
    log_hr: float
    se_log_hr: float
    p_value_two_sided: float
    schoenfeld_power_alpha_05: float | None = None
    assumptions: list[str]


class StudyEffectInput(StrictModel):
    study_id: str
    study_family_id: str
    endpoint_name: str
    endpoint_tier: Literal["PRIMARY", "SECONDARY", "EXPLORATORY"] = "PRIMARY"
    population_key: str
    unit: str
    timepoint: str
    effect_estimate: float
    standard_error: float = Field(gt=0.0)


class MetaAnalysisReport(StrictModel):
    k_studies: int
    endpoint_tier: str
    fixed_effect_estimate: float
    fixed_ci_95: tuple[float, float]
    random_effects_estimate: float
    random_ci_95: tuple[float, float]
    random_p_value: float
    cochrans_q: float
    q_df: int
    heterogeneity_p_value: float
    i_squared_pct: float
    tau_squared: float
    leave_one_out: dict[str, float]
    assumptions: list[str]


def norm_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


def norm_two_sided_p(z: float) -> float:
    return max(0.0, min(1.0, math.erfc(abs(z) / math.sqrt(2.0))))


def norm_ppf(p: float) -> float:
    """Acklam's rational approximation to the standard normal quantile (error < 1.15e-9)."""

    if not 0.0 < p < 1.0:
        raise ValueError("Probability p must lie strictly in (0, 1)")
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )
    plow = 0.02425
    phigh = 1.0 - plow
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
        )
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (
            (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5])
            * q
            / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        )
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
    )


def chi2_sf(x: float, df: int) -> float:
    """Upper tail survival function P(Chi^2_df >= x) via regularized incomplete gamma."""

    if x <= 0.0 or df <= 0:
        return 1.0
    a = 0.5 * df
    z = 0.5 * x
    if z < a + 1.0:
        # Series representation for P(a, z)
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(200):
            ap += 1.0
            term *= z / ap
            total += term
            if abs(term) < abs(total) * 1e-12:
                break
        p_lower = total * math.exp(-z + a * math.log(z) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p_lower))
    # Lentz continued fraction for Q(a, z)
    fpmin = 1e-30
    b_cf = z + 1.0 - a
    c_cf = 1.0 / fpmin
    d_cf = 1.0 / b_cf
    h = d_cf
    for i in range(1, 200):
        an = -i * (i - a)
        b_cf += 2.0
        d_cf = an * d_cf + b_cf
        if abs(d_cf) < fpmin:
            d_cf = fpmin
        c_cf = b_cf + an / c_cf
        if abs(c_cf) < fpmin:
            c_cf = fpmin
        d_cf = 1.0 / d_cf
        delta = d_cf * c_cf
        h *= delta
        if abs(delta - 1.0) < 1e-12:
            break
    return max(0.0, min(1.0, math.exp(-z + a * math.log(z) - math.lgamma(a)) * h))


def _betacf(a: float, b: float, x: float) -> float:
    fpmin = 1e-30
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, 200):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-12:
            break
    return h


def betainc_reg(a: float, b: float, x: float) -> float:
    """Exact regularized incomplete beta function I_x(a, b)."""

    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return max(0.0, min(1.0, bt * _betacf(a, b, x) / a))
    return max(0.0, min(1.0, 1.0 - bt * _betacf(b, a, 1.0 - x) / b))


def analyze_binary_arms(
    treatment_events: int,
    treatment_n: int,
    control_events: int,
    control_n: int,
    *,
    randomized_treatment_n: int | None = None,
    randomized_control_n: int | None = None,
    discontinued_treatment: int = 0,
    discontinued_control: int = 0,
) -> BinaryArmStatsReport:
    """Deterministically compute ARR, RR, RRR, OR, NNT, CIs, power, and dropout diagnostics."""

    if treatment_n <= 0 or control_n <= 0:
        raise ValueError("Arm sample sizes must be strictly positive")
    if not (0 <= treatment_events <= treatment_n and 0 <= control_events <= control_n):
        raise ValueError("Events must satisfy 0 <= events <= n")

    p1 = treatment_events / treatment_n
    p0 = control_events / control_n
    diff = p1 - p0
    z95 = 1.959963984540054

    # Newcombe / Wald unpooled SE for risk difference CI
    se_diff = math.sqrt((p1 * (1.0 - p1) / treatment_n) + (p0 * (1.0 - p0) / control_n))
    arr_ci = (round(max(-1.0, diff - z95 * se_diff), 6), round(min(1.0, diff + z95 * se_diff), 6))

    # Haldane-Anscombe +0.5 continuity correction only when a cell is zero
    warnings: list[str] = []
    if 0 in {treatment_events, control_events, treatment_n - treatment_events, control_n - control_events}:
        e1, n1 = treatment_events + 0.5, treatment_n + 1.0
        e0, n0 = control_events + 0.5, control_n + 1.0
        warnings.append("Applied Haldane-Anscombe +0.5 continuity correction for zero-count 2x2 cell.")
    else:
        e1, n1 = float(treatment_events), float(treatment_n)
        e0, n0 = float(control_events), float(control_n)

    rr = (e1 / n1) / (e0 / n0)
    se_log_rr = math.sqrt((1.0 / e1) - (1.0 / n1) + (1.0 / e0) - (1.0 / n0))
    rr_ci = (round(math.exp(math.log(rr) - z95 * se_log_rr), 6), round(math.exp(math.log(rr) + z95 * se_log_rr), 6))
    rrr = 1.0 - rr

    odds_ratio = (e1 * (n0 - e0)) / ((n1 - e1) * e0)
    se_log_or = math.sqrt((1.0 / e1) + (1.0 / (n1 - e1)) + (1.0 / e0) + (1.0 / (n0 - e0)))
    or_ci = (
        round(math.exp(math.log(odds_ratio) - z95 * se_log_or), 6),
        round(math.exp(math.log(odds_ratio) + z95 * se_log_or), 6),
    )

    p_pool = (treatment_events + control_events) / (treatment_n + control_n)
    se_pool = math.sqrt(p_pool * (1.0 - p_pool) * ((1.0 / treatment_n) + (1.0 / control_n)))
    z_stat = (diff / se_pool) if se_pool > 0 else 0.0
    p_val = norm_two_sided_p(z_stat)

    # Normal approximation two-proportion power at alpha=0.05 (two-sided)
    if se_diff > 0 and se_pool > 0:
        z_crit = z95 * se_pool
        power = norm_cdf((abs(diff) - z_crit) / se_diff) + norm_cdf((-abs(diff) - z_crit) / se_diff)
    else:
        power = 0.05

    nnt = round(1.0 / abs(diff), 4) if abs(diff) > 1e-9 else None

    rand_t = randomized_treatment_n or treatment_n
    rand_c = randomized_control_n or control_n
    miss_t = max(0.0, 100.0 * (rand_t - treatment_n) / max(1, rand_t))
    miss_c = max(0.0, 100.0 * (rand_c - control_n) / max(1, rand_c))
    disc_t = 100.0 * discontinued_treatment / max(1, rand_t)
    disc_c = 100.0 * discontinued_control / max(1, rand_c)
    diff_disc = abs(disc_t - disc_c)
    if diff_disc >= 10.0:
        warnings.append(f"Differential discontinuation ({diff_disc:.1f}%) may violate MAR estimand assumptions.")

    return BinaryArmStatsReport(
        treatment_events=treatment_events,
        treatment_n=treatment_n,
        control_events=control_events,
        control_n=control_n,
        treatment_risk=round(p1, 6),
        control_risk=round(p0, 6),
        absolute_risk_reduction=round(diff, 6),
        arr_ci_95=arr_ci,
        relative_risk=round(rr, 6),
        rr_ci_95=rr_ci,
        relative_risk_reduction=round(rrr, 6),
        odds_ratio=round(odds_ratio, 6),
        or_ci_95=or_ci,
        number_needed_to_treat=nnt,
        p_value_two_sided=round(p_val, 8),
        achieved_power_alpha_05=round(min(1.0, max(0.0, power)), 4),
        missing_data_pct_treatment=round(miss_t, 2),
        missing_data_pct_control=round(miss_c, 2),
        differential_discontinuation_pct=round(diff_disc, 2),
        assumptions=[
            "Independent Bernoulli outcomes within parallel randomized arms",
            "Asymptotic normal log-scale CIs for RR and OR",
        ],
        warnings=warnings,
    )


def analyze_continuous_arms(
    mean_t: float,
    sd_t: float,
    n_t: int,
    mean_c: float,
    sd_c: float,
    n_c: int,
) -> ContinuousArmStatsReport:
    """Compute mean difference, Cohen's d, and small-sample bias-corrected Hedges' g."""

    if n_t < 2 or n_c < 2 or sd_t <= 0 or sd_c <= 0:
        raise ValueError("Continuous arm comparison requires n >= 2 and sd > 0 in both arms")
    z95 = 1.959963984540054
    md = mean_t - mean_c
    se_md = math.sqrt((sd_t**2 / n_t) + (sd_c**2 / n_c))
    df = n_t + n_c - 2
    s_pool = math.sqrt((((n_t - 1) * sd_t**2) + ((n_c - 1) * sd_c**2)) / df)
    d = md / s_pool
    j_corr = 1.0 - (3.0 / (4.0 * df - 1.0))
    g = d * j_corr
    se_g = math.sqrt(((n_t + n_c) / (n_t * n_c)) + (g**2 / (2.0 * (n_t + n_c)))) * j_corr
    p_val = norm_two_sided_p(md / se_md)

    return ContinuousArmStatsReport(
        mean_difference=round(md, 6),
        md_ci_95=(round(md - z95 * se_md, 6), round(md + z95 * se_md, 6)),
        cohens_d=round(d, 6),
        hedges_g=round(g, 6),
        hedges_g_ci_95=(round(g - z95 * se_g, 6), round(g + z95 * se_g, 6)),
        p_value_two_sided=round(p_val, 8),
        assumptions=["Approximate normality of group means and homogeneous variance for pooled SMD"],
    )


def analyze_hazard_ratio(
    hazard_ratio: float,
    ci_lower: float,
    ci_upper: float,
    *,
    total_events: int | None = None,
    allocation_ratio: float = 1.0,
) -> HazardRatioReport:
    """Invert reported time-to-event HR CIs to log-HR SE, p-value, and Schoenfeld event power."""

    if hazard_ratio <= 0 or ci_lower <= 0 or ci_upper <= ci_lower:
        raise ValueError("Hazard ratio and CI bounds must satisfy 0 < ci_lower < ci_upper and hr > 0")
    z95 = 1.959963984540054
    log_hr = math.log(hazard_ratio)
    se = (math.log(ci_upper) - math.log(ci_lower)) / (2.0 * z95)
    p_val = norm_two_sided_p(log_hr / se)

    power: float | None = None
    if total_events is not None and total_events > 0:
        p_alloc = allocation_ratio / (1.0 + allocation_ratio)
        ncp = abs(log_hr) * math.sqrt(total_events * p_alloc * (1.0 - p_alloc))
        power = round(norm_cdf(ncp - z95) + norm_cdf(-ncp - z95), 4)

    return HazardRatioReport(
        hazard_ratio=round(hazard_ratio, 6),
        hr_ci_95=(round(ci_lower, 6), round(ci_upper, 6)),
        log_hr=round(log_hr, 6),
        se_log_hr=round(se, 6),
        p_value_two_sided=round(p_val, 8),
        schoenfeld_power_alpha_05=power,
        assumptions=["Proportional hazards over observation period (Cox / Schoenfeld log-rank asymptotics)"],
    )


def adjust_p_values(
    p_values: list[float],
    method: Literal["bonferroni", "holm", "benjamini_hochberg"] = "holm",
) -> list[float]:
    """Deterministic multiplicity control across primary/secondary endpoint families."""

    m = len(p_values)
    if m == 0:
        return []
    if any(not (0.0 <= p <= 1.0) for p in p_values):
        raise ValueError("All p-values must lie in [0, 1]")

    if method == "bonferroni":
        return [round(min(1.0, p * m), 8) for p in p_values]

    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    adjusted = [0.0] * m
    if method == "holm":
        running_max = 0.0
        for rank, (orig_idx, p) in enumerate(indexed):
            val = min(1.0, p * (m - rank))
            running_max = max(running_max, val)
            adjusted[orig_idx] = round(running_max, 8)
        return adjusted

    # Benjamini-Hochberg step-up FDR
    running_min = 1.0
    for rev_rank, (orig_idx, p) in enumerate(reversed(indexed)):
        rank_1 = m - rev_rank
        val = min(1.0, p * m / rank_1)
        running_min = min(running_min, val)
        adjusted[orig_idx] = round(running_min, 8)
    return adjusted


def subgroup_interaction_test(
    effect_a: float,
    se_a: float,
    effect_b: float,
    se_b: float,
) -> dict[str, float]:
    """Altman-Bland interaction z-test evaluating heterogeneity across two disjoint subgroups."""

    if se_a <= 0 or se_b <= 0:
        raise ValueError("Subgroup standard errors must be positive")
    diff = effect_a - effect_b
    se_diff = math.sqrt(se_a**2 + se_b**2)
    z = diff / se_diff
    return {
        "difference": round(diff, 6),
        "se_difference": round(se_diff, 6),
        "z_score": round(z, 6),
        "interaction_p_value": round(norm_two_sided_p(z), 8),
    }


def random_effects_meta_analysis(
    studies: list[StudyEffectInput],
    *,
    allow_incompatible_pooling: bool = False,
) -> MetaAnalysisReport:
    """DerSimonian-Laird random-effects meta-analysis with compatibility and duplicate guards."""

    if len(studies) < 2:
        raise ValueError("Meta-analysis requires at least 2 independent studies")

    families = [s.study_family_id for s in studies]
    if len(set(families)) != len(families):
        raise ValueError("Refusing to pool dependent evidence sharing the same study_family_id / trial population.")

    tiers = {s.endpoint_tier for s in studies}
    if len(tiers) > 1 and not allow_incompatible_pooling:
        raise ValueError(f"Refusing to pool mixed endpoint tiers ({sorted(tiers)}); keep primary/secondary separate.")

    endpoints = {s.endpoint_name.strip().lower() for s in studies}
    units = {s.unit.strip().lower() for s in studies}
    pops = {s.population_key.strip().lower() for s in studies}
    times = {s.timepoint.strip().lower() for s in studies}

    if not allow_incompatible_pooling and (len(endpoints) > 1 or len(units) > 1 or len(pops) > 1 or len(times) > 1):
        raise ValueError(
            "Incompatible endpoint definitions, populations, units, or observation periods detected; "
            "automatic pooling blocked by default."
        )

    def _compute_dl(items: list[StudyEffectInput]) -> tuple[float, float, float, float, float, float, float]:
        w = [1.0 / (s.standard_error**2) for s in items]
        sum_w = sum(w)
        fe = sum(wi * s.effect_estimate for wi, s in zip(w, items, strict=False)) / sum_w
        se_fe = math.sqrt(1.0 / sum_w)
        q = sum(wi * ((s.effect_estimate - fe) ** 2) for wi, s in zip(w, items, strict=False))
        df = len(items) - 1
        c_denom = sum_w - (sum(wi**2 for wi in w) / sum_w)
        tau2 = max(0.0, (q - df) / c_denom) if c_denom > 0 else 0.0
        w_re = [1.0 / ((s.standard_error**2) + tau2) for s in items]
        sum_w_re = sum(w_re)
        re_est = sum(wi * s.effect_estimate for wi, s in zip(w_re, items, strict=False)) / sum_w_re
        se_re = math.sqrt(1.0 / sum_w_re)
        i2 = max(0.0, 100.0 * (q - df) / q) if q > 0 else 0.0
        return fe, se_fe, re_est, se_re, q, tau2, i2

    z95 = 1.959963984540054
    fe, se_fe, re_est, se_re, q, tau2, i2 = _compute_dl(studies)
    df = len(studies) - 1

    loo: dict[str, float] = {}
    if len(studies) >= 3:
        for idx, excluded in enumerate(studies):
            subset = [s for j, s in enumerate(studies) if j != idx]
            _, _, sub_re, _, _, _, _ = _compute_dl(subset)
            loo[excluded.study_id] = round(sub_re, 6)

    return MetaAnalysisReport(
        k_studies=len(studies),
        endpoint_tier=next(iter(tiers)),
        fixed_effect_estimate=round(fe, 6),
        fixed_ci_95=(round(fe - z95 * se_fe, 6), round(fe + z95 * se_fe, 6)),
        random_effects_estimate=round(re_est, 6),
        random_ci_95=(round(re_est - z95 * se_re, 6), round(re_est + z95 * se_re, 6)),
        random_p_value=round(norm_two_sided_p(re_est / se_re), 8),
        cochrans_q=round(q, 6),
        q_df=df,
        heterogeneity_p_value=round(chi2_sf(q, df), 8),
        i_squared_pct=round(i2, 2),
        tau_squared=round(tau2, 6),
        leave_one_out=loo,
        assumptions=[
            "DerSimonian-Laird moment estimator for between-study variance tau^2",
            "Independent patient populations across pooled study_family_id units",
        ],
    )
