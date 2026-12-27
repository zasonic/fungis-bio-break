"""Section 2 Multidisciplinary Engineering & Pharmaceutical Research Role Contracts.

Defines all 19 required specialist roles as explicit, version-tracked contracts with
input/output schemas, assigned tools, accessible evidence sources, validation rules,
performance KPIs, and escalation conditions, plus non-majority-vote disagreement logging.
"""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import Field

from fungis_bio_break.models import StrictModel
from fungis_bio_break.pharma.models import ChallengeFinding, ClaimVerificationStatus
from fungis_bio_break.pharma.warehouse import PharmaWarehouse


class RoleContract(StrictModel):
    role_id: str
    title: str
    pod: Literal[
        "architecture_and_integration",
        "domain_and_regulatory",
        "data_and_retrieval",
        "quantitative_and_forecasting",
        "medical_ai_runtime",
        "verification_challenge_and_ux",
    ]
    version: str = "0.6.0"
    responsibilities: list[str] = Field(min_length=1)
    input_contract: str
    output_contract: str
    assigned_tools: list[str] = Field(min_length=1)
    evidence_sources: list[str] = Field(min_length=1)
    validation_requirements: list[str] = Field(min_length=1)
    performance_metrics: list[str] = Field(min_length=1)
    error_reporting_channel: str = "audit_events + data_quality_findings"
    escalation_conditions: list[str] = Field(min_length=1)


class RoleAssertion(StrictModel):
    role_id: str
    claim_id: str
    drug_id: str
    verdict: ClaimVerificationStatus
    evidence_source_ids: list[str] = Field(min_length=1)
    rationale: str


REQUIRED_19_ROLES: tuple[RoleContract, ...] = (
    RoleContract(
        role_id="principal-software-architect",
        title="Principal software architect",
        pod="architecture_and_integration",
        responsibilities=["Enforce modular boundaries, zero proprietary AI lock-in, and backward compatibility"],
        input_contract="System compatibility matrix and module dependency graph",
        output_contract="Approved architecture interfaces and ADR audit events",
        assigned_tools=["fbb sources validate", "export_schemas.py"],
        evidence_sources=["pyproject.toml", "schemas/"],
        validation_requirements=["Zero breaking changes to existing CLI and JSON Schemas"],
        performance_metrics=["0 architectural circular imports", "100% schema validation pass rate"],
        escalation_conditions=["Proposed introduction of proprietary cloud inference or breaking schema change"],
    ),
    RoleContract(
        role_id="repository-integration-engineer",
        title="Repository integration engineer",
        pod="architecture_and_integration",
        responsibilities=["Integrate clinical connectors, domain packs, CLI commands, and MCP tools cleanly"],
        input_contract="ConnectorResult and RunManifest envelopes",
        output_contract="Validated CLI/MCP workflows and CI artifacts",
        assigned_tools=["runner.execute", "packs.run_pack", "mcp_server.handle_request"],
        evidence_sources=["registry/sources.yaml", "registry/packs.yaml"],
        validation_requirements=["All existing biodiversity and v0.5.0 tests continue passing"],
        performance_metrics=["100% regression pass rate across Python 3.11-3.13"],
        escalation_conditions=["Regression in existing taxon/strain/chemistry workflows"],
    ),
    RoleContract(
        role_id="pharmaceutical-research-analyst",
        title="Pharmaceutical research analyst",
        pod="domain_and_regulatory",
        responsibilities=["Connect fungal/bacterial strain, BGC, and scaffold biology to clinical program outcomes"],
        input_contract="CanonicalDrug + MicrobialOrigin + BiosyntheticLineage + clinical trial records",
        output_contract="Mechanism-aware program profile and failure scope attribution",
        assigned_tools=["PharmaceuticalEntityResolver", "outcome_classifier"],
        evidence_sources=["chembl", "pubchem", "chebi", "bacdive", "straininfo", "mediadive", "clinicaltrials-gov"],
        validation_requirements=["Never infer biosynthesis without explicit lineage or strain citation"],
        performance_metrics=[">=99% entity resolution precision", "0 fabricated microbial origin claims"],
        escalation_conditions=["Conflicting salt/formulation PK profiles or ambiguous producer taxon"],
    ),
    RoleContract(
        role_id="clinical-literature-analyst",
        title="Clinical literature analyst",
        pod="domain_and_regulatory",
        responsibilities=["Extract PICOTS elements, study design, populations, and subgroup caveats from publications"],
        input_contract="Time-bounded publication and ClinicalTrials.gov records",
        output_contract="PICOTSExtraction with exact source locations",
        assigned_tools=["extract_picots_from_records", "pico-extractor"],
        evidence_sources=["pubmed", "europe-pmc", "openalex", "crossref", "clinicaltrials-gov"],
        validation_requirements=["Every extracted measurement must carry denominator, unit, and source quote/path"],
        performance_metrics=[">=95% required PICOTS field completeness", ">=99% numerical accuracy"],
        escalation_conditions=[
            "Unreported analysis denominator or discordant registry vs publication primary endpoint"
        ],
    ),
    RoleContract(
        role_id="regulatory-document-analyst",
        title="Regulatory document analyst",
        pod="domain_and_regulatory",
        responsibilities=["Map FDA approvals, SPL labels, recalls, CRLs, and ICH guidance into eCTD Modules 1-5"],
        input_contract="openFDA, DailyMed, and regulatory deficiency records",
        output_contract="eCTD Module 1-5 stage completeness report independent of efficacy probability",
        assigned_tools=["evaluate_fda_ectd_completeness"],
        evidence_sources=["openfda", "dailymed", "fda-orange-book", "fda-crl-archive"],
        validation_requirements=["Distinguish binding regulations, final guidance, and draft guidance"],
        performance_metrics=["100% eCTD module traceability"],
        escalation_conditions=["Unresolved Module 3 CMC enforcement hold or CBER vs CDER center ambiguity"],
    ),
    RoleContract(
        role_id="biomedical-data-engineer",
        title="Biomedical data engineer",
        pod="data_and_retrieval",
        responsibilities=["Execute fault-isolated Bronze ingestion and Silver/Gold bitemporal normalization"],
        input_contract="Upstream REST/download responses and RunStore manifests",
        output_contract="Content-addressed Bronze payloads and normalized Silver tables",
        assigned_tools=["RunStore", "fetch_recipe", "PharmaWarehouse.ingest_assertion_records"],
        evidence_sources=["clinicaltrials-gov", "openfda", "dailymed", "rxnorm", "pubmed", "crossref"],
        validation_requirements=["Connector failure must never corrupt previously collected Bronze/Silver records"],
        performance_metrics=["100% raw SHA-256 verification", "0 temporal leakage violations"],
        escalation_conditions=["Upstream schema break or SHA-256 checksum mismatch"],
    ),
    RoleContract(
        role_id="database-architect",
        title="Database architect",
        pod="architecture_and_integration",
        responsibilities=["Maintain the 38-entity bitemporal relational schema and non-destructive SQL migrations"],
        input_contract="Versioned DDL migrations and analytical grain specifications",
        output_contract="Verified SQLite/DuckDB/Parquet tables keyed on (drug, indication, trial, endpoint, date)",
        assigned_tools=["PharmaWarehouse.apply_migrations", "export_gold_json_or_duckdb"],
        evidence_sources=["schema_migrations"],
        validation_requirements=["Idempotent migrations with zero destructive DROP TABLE statements"],
        performance_metrics=["100% migration checksum integrity"],
        escalation_conditions=["Migration checksum drift or foreign-key constraint violation"],
    ),
    RoleContract(
        role_id="medical-ai-integration-engineer",
        title="Medical AI integration engineer",
        pod="medical_ai_runtime",
        responsibilities=["Pin HF commit SHAs, enforce permissive licenses, and manage sequential model load/unload"],
        input_contract="ModelSpec + HardwareCapabilities",
        output_contract="RuntimeTelemetry and pretraining memorization-risk flags",
        assigned_tools=["SequentialModelManager", "inspect_model", "probe_hardware"],
        evidence_sources=["huggingface-hub", "registry/models.yaml"],
        validation_requirements=["Reject proprietary cloud inference hosts and unaccepted gated licenses"],
        performance_metrics=["0 concurrent large-model OOMs", "100% model revision SHA tracking"],
        escalation_conditions=["Historical prediction_cutoff precedes model knowledge_cutoff"],
    ),
    RoleContract(
        role_id="knowledge-graph-engineer",
        title="Knowledge graph engineer",
        pod="data_and_retrieval",
        responsibilities=["Maintain traceable edges from microbial producer/BGC to drug, trial, claim, and outcome"],
        input_contract="Normalized Silver entities and verification statuses",
        output_contract="Dated, source-attributed `evidence_relationships` edges",
        assigned_tools=["traverse_knowledge_graph"],
        evidence_sources=["evidence_relationships", "microbial_origins", "biosynthetic_lineages"],
        validation_requirements=["Every graph edge must reference an evidence_source_id and evidence_date"],
        performance_metrics=["100% edge provenance completeness"],
        escalation_conditions=["Cyclic or contradictory causal edge detected"],
    ),
    RoleContract(
        role_id="information-retrieval-engineer",
        title="Information retrieval engineer",
        pod="data_and_retrieval",
        responsibilities=[
            "Fuse FTS5 BM25, biomedical embeddings, KG expansion, cross-encoder reranking, and NCT dedup"
        ],
        input_contract="Time-bounded query + prediction_cutoff",
        output_contract="RRF-ranked, study-family-deduplicated evidence hits and Recall/MRR/nDCG metrics",
        assigned_tools=["HybridRetriever", "evaluate_retrieval_quality"],
        evidence_sources=["evidence_fts", "evidence_sources"],
        validation_requirements=["Apply prediction_cutoff BEFORE retrieval and deduplicate same-NCT publications"],
        performance_metrics=["Recall@K", "MRR", "nDCG@K", "0% post-cutoff leakage", "0% same-NCT double counting"],
        escalation_conditions=["Zero verified primary sources retrieved for query"],
    ),
    RoleContract(
        role_id="biostatistician",
        title="Biostatistician",
        pod="quantitative_and_forecasting",
        responsibilities=["Compute deterministic ARR, RR, OR, HR, NNT, CIs, power, and random-effects meta-analysis"],
        input_contract="Verified NumericalMeasurement records and study compatibility metadata",
        output_contract="Deterministic EffectEstimate and MetaAnalysisReport with stated assumptions",
        assigned_tools=["pharma.stats"],
        evidence_sources=["clinical_observations", "trial_endpoints"],
        validation_requirements=["Block pooling across incompatible endpoints, units, populations, or timepoints"],
        performance_metrics=["100% deterministic reproducibility against analytical benchmarks"],
        escalation_conditions=["High heterogeneity (I^2 > 75%) or differential treatment discontinuation (>15%)"],
    ),
    RoleContract(
        role_id="bayesian-modeling-specialist",
        title="Bayesian modeling specialist",
        pod="quantitative_and_forecasting",
        responsibilities=["Estimate 7 separate posterior dimensions with historical discounting and conflict checks"],
        input_contract="Deduplicated study outcomes, stage/indication priors, and similarity weights",
        output_contract="BayesianConfidenceAssessment + 7 sensitivity scenarios (never a single collapsed score)",
        assigned_tools=["pharma.bayesian"],
        evidence_sources=["clinical_observations", "outcome_classifications", "confidence_history"],
        validation_requirements=["Never use LLM self-reported confidence; abstain when ESS is insufficient"],
        performance_metrics=["Posterior calibration slope ~ 1.0", "Explicit Box prior-data conflict p-value"],
        escalation_conditions=["Prior-data conflict p < 0.05 or tipping-point sensitivity reversal"],
    ),
    RoleContract(
        role_id="ml-validation-specialist",
        title="Machine learning validation specialist",
        pod="quantitative_and_forecasting",
        responsibilities=["Benchmark competing forecasters against base rates on temporal and grouped holdouts"],
        input_contract="Historical/prospective PredictionRecord cohorts grouped by drug, sponsor, and indication",
        output_contract="ModelComparisonReport with Brier, BSS, ECE, AUROC, AUPRC, and bootstrap CIs",
        assigned_tools=["pharma.evaluation"],
        evidence_sources=["prediction_records", "validation_results"],
        validation_requirements=["Complex models cannot replace base-rate baseline unless Brier Skill Score > 0"],
        performance_metrics=["BSS > 0 over historical base rate", "Zero train/test drug-family leakage"],
        escalation_conditions=["Negative Brier Skill Score or miscalibration (ECE > 0.15)"],
    ),
    RoleContract(
        role_id="scientific-evidence-verification-specialist",
        title="Scientific evidence verification specialist",
        pod="verification_challenge_and_ux",
        responsibilities=["Audit citation existence, SHA-256 authenticity, arithmetic, retractions, and cutoffs"],
        input_contract="EvidenceClaim + Bronze/Silver provenance + Crossref/PubMed metadata",
        output_contract="ClaimVerification (`VERIFIED` .. `RETRACTED`)",
        assigned_tools=["verify_claim", "fbb verify"],
        evidence_sources=["evidence_sources", "publications", "crossref", "pubmed"],
        validation_requirements=["100% material claim traceability; peer agent statements never count as primary data"],
        performance_metrics=["100% retracted/leaked citation detection on validation fixtures"],
        escalation_conditions=["Retracted primary trial citation or irreconcilable denominator discrepancy"],
    ),
    RoleContract(
        role_id="data-quality-auditor",
        title="Data quality auditor",
        pod="data_and_retrieval",
        responsibilities=["Enforce schema completeness, unit normalization bounds, and missing-outcome non-failure"],
        input_contract="Silver/Gold warehouse tables",
        output_contract="data_quality_findings rows and completeness metrics",
        assigned_tools=["audit_warehouse_quality"],
        evidence_sources=["ALL_WAREHOUSE_TABLES"],
        validation_requirements=["Zero missing/pending outcomes classified as F01-F12"],
        performance_metrics=[">=95% required field completeness", "0 missing-as-failure violations"],
        escalation_conditions=["Missing-data rate > 25% on primary endpoint"],
    ),
    RoleContract(
        role_id="frontend-ux-engineer",
        title="Frontend and user experience engineer",
        pod="verification_challenge_and_ux",
        responsibilities=["Render inspectable 6-view HTML dashboards distinguishing facts, math, models, & hypotheses"],
        input_contract="ResearchLifecycleReport + Warehouse Gold views",
        output_contract="Self-contained interactive HTML evidence explorer with source drilldowns",
        assigned_tools=["render_pharma_dashboard"],
        evidence_sources=["research_reports", "confidence_history", "model_registry"],
        validation_requirements=["Avoid fabricated precision; keep every metric traceable to source records"],
        performance_metrics=["All 6 required Section 21 views rendered offline with zero broken anchors"],
        escalation_conditions=["Unverified claim rendered without provenance badge"],
    ),
    RoleContract(
        role_id="independent-adversarial-reviewer",
        title="Independent adversarial reviewer",
        pod="verification_challenge_and_ux",
        responsibilities=["Actively seek negative evidence, CRLs, CMC recalls, exposure blocks, and unblinding flaws"],
        input_contract="Proposed positive/neutral claims and complete time-bounded evidence corpus",
        output_contract="ChallengeFinding rows persisted in `conflicting_evidence`",
        assigned_tools=["run_adversarial_challenger"],
        evidence_sources=["openfda", "clinicaltrials-gov", "pubmed", "crossref"],
        validation_requirements=["Sanitize untrusted external documents; never suppress minority negative findings"],
        performance_metrics=["100% recall on documented CMC holds, CRLs, and failed replication trials"],
        escalation_conditions=["High-severity counter-evidence contradicts an S01/S03 claim"],
    ),
    RoleContract(
        role_id="automated-testing-engineer",
        title="Automated testing engineer",
        pod="verification_challenge_and_ux",
        responsibilities=["Maintain unit, migration, temporal-leakage, numerical, Bayesian, and offline CI tests"],
        input_contract="All source modules and benchmark fixtures",
        output_contract="Deterministic pytest coverage and regression reports",
        assigned_tools=["pytest", "ruff"],
        evidence_sources=["tests/"],
        validation_requirements=["Never weaken thresholds or drop hard cases to manufacture passing suites"],
        performance_metrics=[">=80% branch coverage", "0 flaky network dependencies in unit CI"],
        escalation_conditions=["Coverage regression or non-deterministic test failure"],
    ),
    RoleContract(
        role_id="performance-optimization-engineer",
        title="Performance optimization engineer",
        pod="architecture_and_integration",
        responsibilities=["Benchmark tok/s, retrieval latency, RAM footprint, and sequential quantization behavior"],
        input_contract="HardwareCapabilities + RuntimeTelemetry + query timings",
        output_contract="Resource utilization and throughput benchmarks",
        assigned_tools=["probe_hardware", "SequentialModelManager"],
        evidence_sources=["RuntimeTelemetry"],
        validation_requirements=["Keep core CLI responsive (<250 ms startup) and bounded in memory"],
        performance_metrics=["Retrieval latency ms", "Embedding tok/s", "Peak RSS MiB"],
        escalation_conditions=["Memory footprint exceeds 80% of available host RAM"],
    ),
)


def list_roles() -> dict[str, RoleContract]:
    return {role.role_id: role for role in REQUIRED_19_ROLES}


def reconcile_role_assertions(
    assertions: list[RoleAssertion],
    warehouse: PharmaWarehouse | None = None,
) -> tuple[ClaimVerificationStatus, list[ChallengeFinding]]:
    """Resolve multi-agent assertions via evidence inspection rather than majority voting.

    Even if 4 roles assert `VERIFIED` and 1 role (such as the Independent Adversarial
    Reviewer) presents primary-source `CONTRADICTED` or `RETRACTED` evidence, the
    disagreement is preserved in `conflicting_evidence` and never outvoted!
    """

    if not assertions:
        return "INSUFFICIENT EVIDENCE", []

    verdicts = {a.verdict for a in assertions}
    if "RETRACTED" in verdicts:
        final_status: ClaimVerificationStatus = "RETRACTED"
    elif len(verdicts) == 1:
        final_status = next(iter(verdicts))
    elif "CONTRADICTED" in verdicts and "VERIFIED" in verdicts:
        final_status = "REQUIRES HUMAN REVIEW"
    elif "CONTRADICTED" in verdicts:
        final_status = "CONTRADICTED"
    elif "REQUIRES HUMAN REVIEW" in verdicts:
        final_status = "REQUIRES HUMAN REVIEW"
    else:
        final_status = "PARTIALLY SUPPORTED"

    challenges: list[ChallengeFinding] = []
    if len(verdicts) > 1:
        claim_id = assertions[0].claim_id
        drug_id = assertions[0].drug_id
        all_sources = sorted({sid for a in assertions for sid in a.evidence_source_ids})
        summary = " | ".join(f"[{a.role_id} -> {a.verdict}]: {a.rationale}" for a in assertions)
        cid = hashlib.sha256(f"disagreement:{claim_id}:{summary}".encode()).hexdigest()[:20]
        finding = ChallengeFinding(
            challenge_id=f"chal:{cid}",
            target_claim_id=claim_id,
            drug_id=drug_id,
            severity="high" if "CONTRADICTED" in verdicts or "RETRACTED" in verdicts else "medium",
            category="contradictory_trial_result",
            counter_evidence_summary=f"Persisted inter-role disagreement (majority vote prohibited): {summary}",
            supporting_source_ids=all_sources or ["role:audit"],
            recommended_status=final_status,
        )
        challenges.append(finding)
        if warehouse is not None:
            warehouse.save_challenge(finding)

    return final_status, challenges
