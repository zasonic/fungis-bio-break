"""Typed Pydantic v2 schemas for bitemporal pharmaceutical research intelligence.

Every domain model enforces extra='forbid' (`StrictModel`) and preserves explicit
source provenance, temporal availability cutoffs, and separation between observed
facts, deterministic calculations, calibrated model posteriors, and hypotheses.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from fungis_bio_break.models import StrictModel, utc_now

ClaimVerificationStatus = Literal[
    "VERIFIED",
    "PARTIALLY SUPPORTED",
    "CONTRADICTED",
    "INSUFFICIENT EVIDENCE",
    "REQUIRES HUMAN REVIEW",
    "OUTDATED",
    "RETRACTED",
]

OutcomeCode = Literal[
    "S01",  # Primary endpoint achieved
    "S02",  # Clinical stage completed
    "S03",  # Regulatory approval
    "S04",  # Independent replication
    "S05",  # Sustained clinical benefit
    "F01",  # Insufficient efficacy
    "F02",  # Adverse clinical findings
    "F03",  # Inadequate pharmaceutical exposure
    "F04",  # Enrollment failure
    "F05",  # Trial design limitations
    "F06",  # Insufficient statistical evidence
    "F07",  # Commercial discontinuation
    "F08",  # Manufacturing deficiency
    "F09",  # Regulatory evidence deficiency
    "F10",  # Failure to replicate
    "F11",  # Endpoint selection problem
    "F12",  # Insufficient durability
    "U01",  # Pending outcome
    "U02",  # Insufficient public information
    "U03",  # Conflicting evidence
    "U04",  # Undisclosed discontinuation
    "U05",  # Inconclusive outcome
]

OUTCOME_DESCRIPTIONS: dict[str, str] = {
    "S01": "Primary endpoint achieved",
    "S02": "Clinical stage completed",
    "S03": "Regulatory approval",
    "S04": "Independent replication",
    "S05": "Sustained clinical benefit",
    "F01": "Insufficient efficacy",
    "F02": "Adverse clinical findings",
    "F03": "Inadequate pharmaceutical exposure",
    "F04": "Enrollment failure",
    "F05": "Trial design limitations",
    "F06": "Insufficient statistical evidence",
    "F07": "Commercial discontinuation",
    "F08": "Manufacturing deficiency",
    "F09": "Regulatory evidence deficiency",
    "F10": "Failure to replicate",
    "F11": "Endpoint selection problem",
    "F12": "Insufficient durability",
    "U01": "Pending outcome",
    "U02": "Insufficient public information",
    "U03": "Conflicting evidence",
    "U04": "Undisclosed discontinuation",
    "U05": "Inconclusive outcome",
}

FailureScope = Literal[
    "NONE",
    "MOLECULE",
    "STRAIN_CONSORTIUM",
    "INDICATION",
    "DOSE_EVALUATION",
    "CLINICAL_ENDPOINT",
    "TRIAL_DESIGN",
    "COMMERCIAL_DECISION",
    "CMC_MANUFACTURING",
    "REGULATORY_SUBMISSION",
    "UNRESOLVED_INVESTIGATION",
]

EvidenceOriginKind = Literal[
    "observed_fact",
    "deterministic_calculation",
    "model_prediction",
    "research_hypothesis",
]

MicrobialModality = Literal[
    "fungal_natural_product",
    "fungal_semisynthetic",
    "bacterial_natural_product",
    "bacterial_semisynthetic",
    "synthetic_antifungal",
    "synthetic_antibacterial",
    "microbial_recombinant_biologic",
    "live_biotherapeutic_product",
]


class TemporalMetadata(StrictModel):
    """Bitemporal envelope guarding against historical leakage (Section 7)."""

    event_date: date | None = None
    public_date: date
    ingestion_date: datetime = Field(default_factory=utc_now)
    valid_from: date
    valid_to: date | None = None
    source_version: str = "unspecified"
    source_identifier: str
    document_identifier: str
    prediction_cutoff: date | None = None
    modification_history: list[str] = Field(default_factory=list)
    evidence_accessibility: Literal["public_open", "public_restricted_license", "credentialed", "internal"] = (
        "public_open"
    )
    memorization_risk: bool = False

    @model_validator(mode="after")
    def _validate_temporal_order(self) -> TemporalMetadata:
        if self.valid_to is not None and self.valid_to < self.valid_from:
            raise ValueError(f"valid_to ({self.valid_to}) cannot precede valid_from ({self.valid_from})")
        return self

    def is_visible_at(self, cutoff: date) -> bool:
        """Return True iff the record was publicly available and active at `cutoff`."""

        if self.public_date > cutoff:
            return False
        if self.valid_from > cutoff:
            return False
        if self.valid_to is not None and self.valid_to <= cutoff:
            return False
        return True


class TemporalLeakageFinding(StrictModel):
    record_id: str
    leakage_category: Literal[
        "post_cutoff_public_date",
        "post_cutoff_final_enrollment",
        "post_cutoff_termination_reason",
        "post_cutoff_regulatory_decision",
        "post_cutoff_clinical_results",
        "post_cutoff_publication",
        "post_cutoff_revision",
        "model_pretraining_memorization_risk",
    ]
    cutoff_date: date
    offending_date: date | None = None
    detail: str


class MicrobialOrigin(StrictModel):
    """Links a pharmaceutical to its fungal, yeast, or bacterial producer/target/consortium."""

    origin_id: str
    organism_name: str
    organism_group: Literal["fungi", "yeast", "bacteria", "archaea"]
    relationship_role: Literal[
        "biosynthetic_producer",
        "semisynthetic_precursor_producer",
        "recombinant_expression_host",
        "live_biotherapeutic_consortium_member",
        "antimicrobial_target_pathogen",
    ]
    modality: MicrobialModality
    ncbi_taxon_id: int | None = None
    gbif_usage_key: str | None = None
    strain_identifier: str | None = None
    bacdive_id: str | None = None
    mediadive_medium_id: str | None = None
    notes: str = ""


class BiosyntheticLineage(StrictModel):
    """Links a pharmaceutical to BGCs, natural-product scaffolds, targets, and AMR genes."""

    lineage_id: str
    scaffold_class: str
    mibig_bgc_id: str | None = None
    chebi_id: str | None = None
    chembl_id: str | None = None
    pubchem_cid: str | None = None
    inchikey: str | None = None
    target_gene_or_protein: str | None = None
    target_uniprot_id: str | None = None
    target_pdb_id: str | None = None
    resistance_catalog_ref: str | None = None


class CanonicalDrug(StrictModel):
    """Resolved pharmaceutical entity across codes, generics, brands, salts, and strains."""

    drug_id: str
    canonical_name: str
    rxcui: str | None = None
    chembl_id: str | None = None
    pubchem_cid: str | None = None
    chebi_id: str | None = None
    inchikey: str | None = None
    unii: str | None = None
    generic_names: list[str] = Field(default_factory=list)
    brand_names: list[str] = Field(default_factory=list)
    development_codes: list[str] = Field(default_factory=list)
    fda_application_numbers: list[str] = Field(default_factory=list)
    distinct_formulations: list[str] = Field(default_factory=list)
    microbial_origins: list[MicrobialOrigin] = Field(default_factory=list)
    biosynthetic_lineages: list[BiosyntheticLineage] = Field(default_factory=list)
    resolution_method: Literal["deterministic_id", "curated_alias", "fuzzy_reviewed"] = "deterministic_id"
    resolution_confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class NumericalMeasurement(StrictModel):
    """Deterministic clinical measurement retaining exact source location and denominator."""

    measurement_id: str
    source_id: str
    source_location: str
    metric_name: str
    original_value: float
    original_unit: str
    normalized_value: float
    normalized_unit: str
    study_arm: str
    events: int | None = None
    denominator: int | None = Field(default=None, ge=0)
    observation_time: str
    ci_lower: float | None = None
    ci_upper: float | None = None
    p_value: float | None = Field(default=None, ge=0.0, le=1.0)
    origin_kind: Literal["reported", "independently_calculated"] = "reported"
    extraction_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    verification_status: ClaimVerificationStatus = "VERIFIED"

    @model_validator(mode="after")
    def _validate_numeric_consistency(self) -> NumericalMeasurement:
        if self.events is not None and self.denominator is not None and self.events > self.denominator:
            raise ValueError(f"events ({self.events}) cannot exceed denominator ({self.denominator})")
        if self.events is not None and self.events < 0:
            raise ValueError("events cannot be negative")
        if self.ci_lower is not None and self.ci_upper is not None and self.ci_lower > self.ci_upper:
            raise ValueError(f"ci_lower ({self.ci_lower}) cannot exceed ci_upper ({self.ci_upper})")
        return self


class PICOTSExtraction(StrictModel):
    """Structured clinical trial evidence extraction (Section 11)."""

    extraction_id: str
    clinical_trial_id: str
    drug_id: str
    indication: str
    population: str
    intervention: str
    comparator: str
    outcome: str
    time: str
    setting: str
    trial_phase: str
    enrollment_count: int | None = Field(default=None, ge=0)
    enrollment_type: Literal["ACTUAL", "ESTIMATED", "UNKNOWN"] = "UNKNOWN"
    randomization: str = "unspecified"
    blinding: str = "unspecified"
    study_design: str = "unspecified"
    study_duration: str = "unspecified"
    prespecified_primary_endpoints: list[str] = Field(default_factory=list)
    secondary_endpoints: list[str] = Field(default_factory=list)
    exploratory_endpoints: list[str] = Field(default_factory=list)
    analysis_population: str = "unspecified"
    baseline_characteristics: dict[str, Any] = Field(default_factory=dict)
    treatment_discontinuations: dict[str, float] = Field(default_factory=dict)
    missing_observations_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    measurements: list[NumericalMeasurement] = Field(default_factory=list)
    subgroup_findings: list[str] = Field(default_factory=list)
    funding_disclosures: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    independent_replication: bool = False
    publication_corrections: list[str] = Field(default_factory=list)
    temporal: TemporalMetadata


class EvidenceClaim(StrictModel):
    claim_id: str
    drug_id: str
    indication: str | None = None
    clinical_trial_id: str | None = None
    statement: str
    origin_kind: EvidenceOriginKind = "observed_fact"
    supporting_source_ids: list[str] = Field(min_length=1)
    source_quotes: list[str] = Field(default_factory=list)
    numerical_measurements: list[NumericalMeasurement] = Field(default_factory=list)
    temporal: TemporalMetadata


class ClaimVerification(StrictModel):
    verification_id: str
    claim_id: str
    status: ClaimVerificationStatus
    citation_exists: bool
    source_authentic: bool
    numerics_verified: bool
    temporally_valid: bool
    not_retracted: bool
    independent_sources_count: int = Field(ge=0)
    verifier_model_or_rule: str
    contradicting_source_ids: list[str] = Field(default_factory=list)
    rationale: str


class ChallengeFinding(StrictModel):
    challenge_id: str
    target_claim_id: str
    drug_id: str
    severity: Literal["high", "medium", "low"]
    category: Literal[
        "contradictory_trial_result",
        "regulatory_deficiency_or_crl",
        "manufacturing_or_cmc_recall",
        "exposure_or_surfactant_inhibition",
        "trial_design_or_unblinding_bias",
        "duplicate_study_population",
        "retraction_or_erratum",
        "missing_primary_outcome",
    ]
    counter_evidence_summary: str
    supporting_source_ids: list[str] = Field(min_length=1)
    recommended_status: ClaimVerificationStatus


class OutcomeClassification(StrictModel):
    """Multidimensional pharmaceutical outcome classification (Section 13)."""

    classification_id: str
    drug_id: str
    indication: str
    clinical_trial_id: str | None = None
    codes: list[OutcomeCode] = Field(min_length=1)
    failure_scope: FailureScope = "NONE"
    evidence_status: Literal["documented", "pending", "missing_public_data", "conflicting"]
    rationale: str
    supporting_source_ids: list[str] = Field(default_factory=list)
    as_of_date: date

    @model_validator(mode="after")
    def _prevent_missing_as_failure(self) -> OutcomeClassification:
        failure_codes = [code for code in self.codes if code.startswith("F")]
        if self.evidence_status in {"pending", "missing_public_data"} and failure_codes:
            raise ValueError(
                f"Missing or pending outcomes ({self.evidence_status}) must never be automatically "
                f"classified as pharmaceutical failures ({failure_codes}); use U01/U02 instead."
            )
        return self


class SimilarityDimensionScore(StrictModel):
    dimension: Literal[
        "disease_classification",
        "clinical_study_population",
        "disease_severity",
        "clinical_endpoint_definitions",
        "comparator_characteristics",
        "background_treatment",
        "study_duration",
        "statistical_methodology",
        "trial_phase",
        "clinical_setting",
        "published_therapeutic_mechanism",
        "regulatory_context",
        "evidence_quality",
    ]
    metric_used: str
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    weight: float = Field(ge=0.0)
    available: bool = True
    explanation: str


class StudySimilarityReport(StrictModel):
    query_study_id: str
    reference_study_id: str
    weight_profile_version: str
    dimension_scores: list[SimilarityDimensionScore]
    overall_contextual_similarity: float = Field(ge=0.0, le=1.0)
    data_coverage: float = Field(ge=0.0, le=1.0)
    missing_dimensions: list[str]
    borrowing_justified: bool = False
    explanation: str
    limitations: list[str]


class PosteriorDimension(StrictModel):
    """Single uncollapsed Bayesian probability or evidence dimension (Section 16)."""

    dimension_name: Literal[
        "scientific_evidence_strength",
        "clinical_endpoint_success_prob",
        "meaningful_benefit_prob",
        "stage_transition_prob",
        "regulatory_outcome_prob",
        "evidence_completeness",
        "prediction_reliability",
    ]
    abstained: bool = False
    abstention_reason: str | None = None
    prior_name: str
    prior_mean: float | None = Field(default=None, ge=0.0, le=1.0)
    posterior_mean: float | None = Field(default=None, ge=0.0, le=1.0)
    posterior_median: float | None = Field(default=None, ge=0.0, le=1.0)
    credible_interval_95: tuple[float, float] | None = None
    prediction_interval_95: tuple[float, float] | None = None
    effective_sample_size: float = Field(default=0.0, ge=0.0)
    historical_discount_factor: float = Field(default=0.0, ge=0.0, le=1.0)
    prior_data_conflict_p: float | None = Field(default=None, ge=0.0, le=1.0)


class SensitivityScenario(StrictModel):
    scenario_name: Literal[
        "current_evidence_only",
        "comparable_historical_evidence",
        "conservative_assumptions",
        "exclude_most_influential_study",
        "adverse_missing_data_tipping_point",
        "independent_replication_only",
        "include_documented_negative_evidence",
    ]
    endpoint_success_mean: float | None = Field(default=None, ge=0.0, le=1.0)
    credible_interval_95: tuple[float, float] | None = None
    delta_from_primary: float | None = None
    note: str


class BayesianConfidenceAssessment(StrictModel):
    """Seven-dimension uncollapsed Bayesian confidence report (Section 16)."""

    assessment_id: str
    drug_id: str
    indication: str
    development_stage: str
    as_of_date: date
    scientific_evidence_strength: PosteriorDimension
    clinical_endpoint_success_prob: PosteriorDimension
    meaningful_benefit_prob: PosteriorDimension
    stage_transition_prob: PosteriorDimension
    regulatory_outcome_prob: PosteriorDimension
    evidence_completeness: PosteriorDimension
    prediction_reliability: PosteriorDimension
    sensitivity_scenarios: list[SensitivityScenario] = Field(default_factory=list)
    assumptions: list[str] = Field(min_length=1)
    correlated_evidence_deduplicated: bool = True
    uses_llm_self_reported_confidence: Literal[False] = False


class PredictionRecord(StrictModel):
    prediction_id: str
    drug_id: str
    indication: str
    clinical_trial_id: str | None = None
    target_event: str
    forecaster_name: str
    forecaster_version: str
    prediction_cutoff: date
    predicted_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    abstained: bool = False
    credible_interval_95: tuple[float, float] | None = None
    evidence_snapshot_sha256: str
    memorization_risk: bool = False
    observed_outcome: int | None = Field(default=None, ge=0, le=1)
    observed_date: date | None = None


class ExpertOverrideRecord(StrictModel):
    """Immutable audit record of human expert review and overrides (Section 18)."""

    review_id: str
    prediction_id: str
    reviewer_identifier: str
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
    ]
    original_model_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_snapshot_sha256: str
    independent_expert_probability: float = Field(ge=0.0, le=1.0)
    expert_confidence: float = Field(ge=0.0, le=1.0)
    disagreement_reason: str
    proposed_override_probability: float = Field(ge=0.0, le=1.0)
    final_decision: Literal["retain_model", "accept_expert_override", "blend_human_ai", "abstain_for_more_data"]
    final_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    recorded_at: datetime = Field(default_factory=utc_now)
    observed_outcome: int | None = Field(default=None, ge=0, le=1)


class ResearchLifecycleReport(StrictModel):
    """Structured output of the 22-step bounded research loop (Section 22)."""

    session_id: str
    research_question: str
    drug_id: str
    indication: str
    prediction_cutoff: date
    steps_completed: list[str]
    stopping_reason: str
    canonical_drug: CanonicalDrug
    evidence_record_count: int
    deduplicated_study_count: int
    temporal_leakage_violations: int
    verifications: list[ClaimVerification]
    challenges: list[ChallengeFinding]
    outcomes: list[OutcomeClassification]
    confidence: BayesianConfidenceAssessment
    predictions: list[PredictionRecord]
    limitations: list[str]
    unresolved_questions: list[str]
