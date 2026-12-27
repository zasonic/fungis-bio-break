"""Human Judgment, Expert Overrides & Comparative AI-Human Value Tracking (Section 18).

Preserves original historical AI forecasts immutably alongside expert assessments and
subsequent observed clinical outcomes, measuring where human review adds predictive value
over AI alone and historical base rates.
"""

from __future__ import annotations

import hashlib
from typing import Literal

from fungis_bio_break.models import StrictModel
from fungis_bio_break.pharma.models import ExpertOverrideRecord, PredictionRecord
from fungis_bio_break.pharma.warehouse import PharmaWarehouse


class HumanAIComparisonReport(StrictModel):
    n_evaluated_overrides: int
    brier_ai_alone: float | None
    brier_human_alone: float | None
    brier_historical_baseline: float | None
    brier_combined_human_ai: float | None
    human_adds_measurable_value_over_ai: bool
    combined_beats_all_single_sources: bool
    value_by_review_category: dict[str, float]


def create_expert_override(
    warehouse: PharmaWarehouse,
    *,
    prediction: PredictionRecord,
    reviewer_identifier: str,
    review_category: Literal[
        "causal_interpretation",
        "clinical_relevance",
        "meaningful_benefit_threshold",
        "evidence_applicability",
        "contradictory_findings",
        "patient_population_difference",
        "statistical_assumptions",
        "regulatory_interpretation",
        "missing_evidence",
        "unsupported_extrapolation",
    ],
    independent_expert_probability: float,
    expert_confidence: float,
    disagreement_reason: str,
    final_decision: Literal["retain_model", "accept_expert_override", "blend_human_ai", "abstain_for_more_data"],
) -> ExpertOverrideRecord:
    """Record an immutable human override without modifying the original `PredictionRecord`."""

    ai_p = prediction.predicted_probability
    if final_decision == "retain_model":
        final_p = ai_p
    elif final_decision == "accept_expert_override":
        final_p = independent_expert_probability
    elif final_decision == "blend_human_ai":
        if ai_p is None:
            final_p = independent_expert_probability
        else:
            w_h = max(0.1, min(0.9, expert_confidence))
            final_p = round(w_h * independent_expert_probability + (1.0 - w_h) * ai_p, 6)
    else:
        final_p = None

    rid = hashlib.sha256(
        f"rev:{prediction.prediction_id}:{reviewer_identifier}:{review_category}:{disagreement_reason}".encode()
    ).hexdigest()[:18]
    record = ExpertOverrideRecord(
        review_id=f"rev:{rid}",
        prediction_id=prediction.prediction_id,
        reviewer_identifier=reviewer_identifier,
        review_category=review_category,
        original_model_probability=ai_p,
        evidence_snapshot_sha256=prediction.evidence_snapshot_sha256,
        independent_expert_probability=independent_expert_probability,
        expert_confidence=expert_confidence,
        disagreement_reason=disagreement_reason,
        proposed_override_probability=independent_expert_probability,
        final_decision=final_decision,
        final_probability=final_p,
        observed_outcome=prediction.observed_outcome,
    )
    warehouse.save_expert_override(record)
    return record


def evaluate_human_vs_ai_overrides(
    overrides: list[ExpertOverrideRecord],
    *,
    historical_base_rate: float = 0.35,
) -> HumanAIComparisonReport:
    """Measure Brier accuracy across AI alone, Human alone, Base Rate, and Combined assessment."""

    resolved = [o for o in overrides if o.observed_outcome is not None and o.original_model_probability is not None]
    if not resolved:
        return HumanAIComparisonReport(
            n_evaluated_overrides=0,
            brier_ai_alone=None,
            brier_human_alone=None,
            brier_historical_baseline=None,
            brier_combined_human_ai=None,
            human_adds_measurable_value_over_ai=False,
            combined_beats_all_single_sources=False,
            value_by_review_category={},
        )

    n = len(resolved)
    brier_ai = (
        sum((float(o.original_model_probability or 0.0) - int(o.observed_outcome or 0)) ** 2 for o in resolved) / n
    )
    brier_hu = sum((o.independent_expert_probability - int(o.observed_outcome or 0)) ** 2 for o in resolved) / n
    brier_base = sum((historical_base_rate - int(o.observed_outcome or 0)) ** 2 for o in resolved) / n
    brier_comb = (
        sum(
            (
                float(
                    o.final_probability
                    if o.final_probability is not None
                    else (0.5 * o.independent_expert_probability + 0.5 * float(o.original_model_probability or 0.0))
                )
                - int(o.observed_outcome or 0)
            )
            ** 2
            for o in resolved
        )
        / n
    )

    by_cat: dict[str, list[float]] = {}
    for o in resolved:
        y = int(o.observed_outcome or 0)
        ai_err = (float(o.original_model_probability or 0.0) - y) ** 2
        hu_err = (o.independent_expert_probability - y) ** 2
        # Positive delta means human reduced squared error vs AI alone
        by_cat.setdefault(o.review_category, []).append(ai_err - hu_err)

    cat_gains = {cat: round(sum(vals) / len(vals), 6) for cat, vals in sorted(by_cat.items())}

    return HumanAIComparisonReport(
        n_evaluated_overrides=n,
        brier_ai_alone=round(brier_ai, 6),
        brier_human_alone=round(brier_hu, 6),
        brier_historical_baseline=round(brier_base, 6),
        brier_combined_human_ai=round(brier_comb, 6),
        human_adds_measurable_value_over_ai=brier_hu < brier_ai or brier_comb < brier_ai,
        combined_beats_all_single_sources=brier_comb <= min(brier_ai, brier_hu, brier_base),
        value_by_review_category=cat_gains,
    )
