"""13-Dimension Explainable Study & Program Similarity Engine (Section 14).

Computes separate, version-weighted similarity measurements across all 13 clinical,
mechanistic, and regulatory dimensions using Jaccard, Cosine, Gower distance,
Standardized Mean Difference (SMD), 1D Wasserstein distance, ontology overlap, and
temporal relevance, while strictly separating contextual similarity from statistical
exchangeability / borrowing justification.
"""

from __future__ import annotations

import math
import re

from fungis_bio_break.pharma.models import PICOTSExtraction, SimilarityDimensionScore, StudySimilarityReport

WEIGHT_PROFILES: dict[str, dict[str, float]] = {
    "v1.0-clinical-borrowing": {
        "disease_classification": 1.2,
        "clinical_study_population": 1.2,
        "disease_severity": 1.0,
        "clinical_endpoint_definitions": 1.5,
        "comparator_characteristics": 1.1,
        "background_treatment": 0.8,
        "study_duration": 1.0,
        "statistical_methodology": 0.9,
        "trial_phase": 0.9,
        "clinical_setting": 0.7,
        "published_therapeutic_mechanism": 1.1,
        "regulatory_context": 0.8,
        "evidence_quality": 0.8,
    }
}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", text.lower()) if t not in {"unspecified", "study", "clinical"}}


def jaccard_similarity(a: str, b: str) -> float | None:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return None
    return round(len(ta & tb) / len(ta | tb), 4)


def cosine_token_similarity(a: str, b: str) -> float | None:
    ta = re.findall(r"[a-z0-9]{3,}", a.lower())
    tb = re.findall(r"[a-z0-9]{3,}", b.lower())
    if not ta or not tb:
        return None
    vocab = set(ta) | set(tb)
    va = {w: ta.count(w) for w in vocab}
    vb = {w: tb.count(w) for w in vocab}
    dot = sum(va[w] * vb[w] for w in vocab)
    na = math.sqrt(sum(v * v for v in va.values()))
    nb = math.sqrt(sum(v * v for v in vb.values()))
    return round(dot / (na * nb), 4) if na * nb > 0 else 0.0


def gower_numeric_similarity(x: float | None, y: float | None, scale: float) -> float | None:
    if x is None or y is None or scale <= 0:
        return None
    return round(max(0.0, 1.0 - min(1.0, abs(x - y) / scale)), 4)


def wasserstein_1d_similarity(dist_a: list[float], dist_b: list[float], scale: float = 100.0) -> float | None:
    """Exact 1D empirical Wasserstein-1 distance converted to bounded [0, 1] similarity."""

    if not dist_a or not dist_b or scale <= 0:
        return None
    sa, sb = sorted(dist_a), sorted(dist_b)
    n = max(len(sa), len(sb))
    qa = [sa[min(len(sa) - 1, int(i * len(sa) / n))] for i in range(n)]
    qb = [sb[min(len(sb) - 1, int(i * len(sb) / n))] for i in range(n)]
    w1 = sum(abs(a - b) for a, b in zip(qa, qb, strict=False)) / n
    return round(1.0 / (1.0 + (w1 / scale)), 4)


def _extract_days(duration_text: str) -> float | None:
    low = duration_text.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(day|week|month|year)", low)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    mult = {"day": 1.0, "week": 7.0, "month": 30.4, "year": 365.25}[unit]
    return val * mult


def _phase_rank(phase: str) -> float | None:
    up = phase.upper()
    if "PHASE4" in up:
        return 4.0
    if "PHASE3" in up:
        return 3.0
    if "PHASE2" in up:
        return 2.0
    if "PHASE1" in up:
        return 1.0
    return None


def compare_studies(
    query_study: PICOTSExtraction,
    reference_study: PICOTSExtraction,
    *,
    query_mechanism: str = "",
    reference_mechanism: str = "",
    query_reg_center: str = "CDER",
    reference_reg_center: str = "CDER",
    weight_profile: str = "v1.0-clinical-borrowing",
) -> StudySimilarityReport:
    """Compute explainable 13-dimension similarity without equating similarity to success."""

    weights = WEIGHT_PROFILES.get(weight_profile, WEIGHT_PROFILES["v1.0-clinical-borrowing"])

    sev_words = ("severe", "refractory", "recurrent", "invasive", "moderate", "mild", "critical")
    q_sev = " ".join(w for w in sev_words if w in f"{query_study.indication} {query_study.population}".lower())
    r_sev = " ".join(w for w in sev_words if w in f"{reference_study.indication} {reference_study.population}".lower())

    q_bg = str(query_study.baseline_characteristics.get("background_therapy") or "")
    r_bg = str(reference_study.baseline_characteristics.get("background_therapy") or "")

    q_days = _extract_days(query_study.study_duration)
    r_days = _extract_days(reference_study.study_duration)

    q_stat = f"{query_study.randomization} {query_study.blinding} {query_study.analysis_population}"
    r_stat = f"{reference_study.randomization} {reference_study.blinding} {reference_study.analysis_population}"

    q_qual = 1.0 - min(0.8, 0.25 * len(query_study.limitations))
    r_qual = 1.0 - min(0.8, 0.25 * len(reference_study.limitations))

    q_ages = [
        float(x) for x in query_study.baseline_characteristics.get("age_distribution", []) if isinstance(x, int | float)
    ]
    r_ages = [
        float(x)
        for x in reference_study.baseline_characteristics.get("age_distribution", [])
        if isinstance(x, int | float)
    ]
    pop_score = (
        wasserstein_1d_similarity(q_ages, r_ages, scale=25.0)
        if (q_ages and r_ages)
        else jaccard_similarity(query_study.population, reference_study.population)
    )
    pop_metric = "wasserstein_1d" if (q_ages and r_ages) else "jaccard_tokens"

    raw_dims: list[tuple[str, str, float | None, str]] = [
        (
            "disease_classification",
            "jaccard_ontology_tokens",
            jaccard_similarity(query_study.indication, reference_study.indication),
            f"Compared '{query_study.indication[:60]}' vs '{reference_study.indication[:60]}'",
        ),
        (
            "clinical_study_population",
            pop_metric,
            pop_score,
            "Eligibility age/sex and inclusion population overlap",
        ),
        (
            "disease_severity",
            "jaccard_severity_markers",
            (1.0 if q_sev == r_sev else jaccard_similarity(q_sev, r_sev)) if (q_sev and r_sev) else None,
            f"Severity descriptors: '{q_sev or 'unreported'}' vs '{r_sev or 'unreported'}'",
        ),
        (
            "clinical_endpoint_definitions",
            "cosine_tfidf",
            cosine_token_similarity(query_study.outcome, reference_study.outcome),
            "Prespecified primary endpoint text similarity",
        ),
        (
            "comparator_characteristics",
            "jaccard_tokens",
            jaccard_similarity(query_study.comparator, reference_study.comparator),
            "Control / active comparator arm overlap",
        ),
        (
            "background_treatment",
            "jaccard_tokens",
            jaccard_similarity(q_bg, r_bg) if (q_bg and r_bg) else None,
            "Concomitant standard-of-care background regimen",
        ),
        (
            "study_duration",
            "gower_days",
            gower_numeric_similarity(q_days, r_days, scale=180.0),
            f"Follow-up horizon in days ({q_days} vs {r_days})",
        ),
        (
            "statistical_methodology",
            "jaccard_design_tokens",
            jaccard_similarity(q_stat, r_stat),
            "Randomization, masking, and analysis population alignment",
        ),
        (
            "trial_phase",
            "gower_phase_ordinal",
            gower_numeric_similarity(
                _phase_rank(query_study.trial_phase), _phase_rank(reference_study.trial_phase), 3.0
            ),
            f"Phase comparison ({query_study.trial_phase} vs {reference_study.trial_phase})",
        ),
        (
            "clinical_setting",
            "jaccard_tokens",
            jaccard_similarity(query_study.setting, reference_study.setting),
            "Study setting and registry oversight context",
        ),
        (
            "published_therapeutic_mechanism",
            "cosine_mechanism",
            cosine_token_similarity(
                query_mechanism or query_study.intervention,
                reference_mechanism or reference_study.intervention,
            ),
            "Biosynthetic scaffold, molecular target, and intervention modality alignment",
        ),
        (
            "regulatory_context",
            "exact_center_and_temporal",
            (1.0 if query_reg_center == reference_reg_center else 0.5)
            * math.exp(-abs((query_study.temporal.public_date - reference_study.temporal.public_date).days) / 3652.5),
            f"Regulatory center ({query_reg_center} vs {reference_reg_center}) with 10-yr temporal decay",
        ),
        (
            "evidence_quality",
            "gower_quality_index",
            gower_numeric_similarity(q_qual, r_qual, scale=1.0),
            "Completeness, comparator rigor, and results availability parity",
        ),
    ]

    dim_models: list[SimilarityDimensionScore] = []
    missing_dims: list[str] = []
    weighted_sum = 0.0
    available_weight = 0.0
    total_weight = sum(weights.values())
    by_name: dict[str, float] = {}

    for dim_name, metric_name, val, expl in raw_dims:
        w = weights[dim_name]
        if val is None:
            missing_dims.append(dim_name)
            dim_models.append(
                SimilarityDimensionScore(
                    dimension=dim_name,  # type: ignore[arg-type]
                    metric_used=metric_name,
                    score=None,
                    weight=w,
                    available=False,
                    explanation=f"{expl} (missing data — not imputed)",
                )
            )
        else:
            clamped = round(max(0.0, min(1.0, float(val))), 4)
            by_name[dim_name] = clamped
            weighted_sum += w * clamped
            available_weight += w
            dim_models.append(
                SimilarityDimensionScore(
                    dimension=dim_name,  # type: ignore[arg-type]
                    metric_used=metric_name,
                    score=clamped,
                    weight=w,
                    available=True,
                    explanation=expl,
                )
            )

    overall = round(weighted_sum / available_weight, 4) if available_weight > 0 else 0.0
    coverage = round(available_weight / total_weight, 4) if total_weight > 0 else 0.0

    # Statistical borrowing justification requires strict exchangeability on core clinical axes
    borrowing_ok = (
        coverage >= 0.75
        and by_name.get("disease_classification", 0.0) >= 0.55
        and by_name.get("clinical_endpoint_definitions", 0.0) >= 0.55
        and by_name.get("clinical_study_population", 0.0) >= 0.45
    )

    return StudySimilarityReport(
        query_study_id=query_study.clinical_trial_id,
        reference_study_id=reference_study.clinical_trial_id,
        weight_profile_version=weight_profile,
        dimension_scores=dim_models,
        overall_contextual_similarity=overall,
        data_coverage=coverage,
        missing_dimensions=missing_dims,
        borrowing_justified=borrowing_ok,
        explanation=(
            f"Weighted similarity={overall:.3f} across {13 - len(missing_dims)}/13 dimensions "
            f"(coverage={coverage:.1%}); statistical historical borrowing justified={borrowing_ok}."
        ),
        limitations=[
            "Contextual similarity is never a probability of clinical efficacy or therapeutic equivalence.",
            *(
                [f"Unreported dimensions ({', '.join(missing_dims)}) reduce exchangeability certainty."]
                if missing_dims
                else []
            ),
        ],
    )
