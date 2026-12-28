"""Independent fungal & bacterial pharmaceutical research intelligence subsystem.

Extends Fungi's Bio Break from microbial strain, chemistry, and taxonomic provenance
through clinical trial PICOTS extraction, bitemporal point-in-time warehousing, FDA eCTD
Modules 1-5 regulatory organization, multidimensional outcome taxonomy (S01-S05 / F01-F12 /
U01-U05), 13-dimension study similarity, deterministic biostatistics, 7-dimension Bayesian
confidence estimation, competing forecaster evaluation, human override ledgers, and
independent adversarial claim verification without proprietary cloud AI dependencies.
"""

from fungis_bio_break.pharma.aact_loader import AACTImportReport, import_aact_snapshot
from fungis_bio_break.pharma.models import (
    BayesianConfidenceAssessment,
    BiosyntheticLineage,
    CanonicalDrug,
    ClaimVerification,
    ClaimVerificationStatus,
    ExpertOverrideRecord,
    FailureScope,
    MicrobialOrigin,
    NumericalMeasurement,
    OutcomeClassification,
    OutcomeCode,
    PICOTSExtraction,
    PosteriorDimension,
    PredictionRecord,
    TemporalMetadata,
)

__all__ = [
    "AACTImportReport",
    "BayesianConfidenceAssessment",
    "BiosyntheticLineage",
    "CanonicalDrug",
    "ClaimVerification",
    "ClaimVerificationStatus",
    "ExpertOverrideRecord",
    "FailureScope",
    "MicrobialOrigin",
    "NumericalMeasurement",
    "OutcomeClassification",
    "OutcomeCode",
    "PICOTSExtraction",
    "PosteriorDimension",
    "PredictionRecord",
    "TemporalMetadata",
    "import_aact_snapshot",
]
