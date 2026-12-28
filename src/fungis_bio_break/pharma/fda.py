"""FDA Regulatory Evidence Framework & eCTD Module 1-5 Completeness Engine (Section 12).

Organizes public clinical, SPL, approval, enforcement, and microbial CMC evidence into
eCTD Modules 1-5, tracks applicable FDA forms and ICH/FDA guidances by legal authority
level, and maintains strict independence between documentation completeness and
therapeutic effectiveness probabilities.
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from fungis_bio_break.models import AssertionRecord, StrictModel
from fungis_bio_break.pharma.models import CanonicalDrug

AuthorityLevel = Literal[
    "binding_requirement",
    "final_guidance",
    "draft_guidance",
    "optional_recommendation",
    "internal_research_practice",
]

RegulatoryStage = Literal["PRE_IND", "IND", "EOP2", "PRE_NDA", "NDA_BLA", "POST_APPROVAL"]


class GuidanceReference(StrictModel):
    ref_id: str
    title: str
    edition_status: str
    authority_level: AuthorityLevel
    ectd_module: int = Field(ge=1, le=5)


class FDAFormSpec(StrictModel):
    form_id: str
    title: str
    ectd_module: int = Field(ge=1, le=5)
    authority_level: AuthorityLevel
    applicable_stages: list[RegulatoryStage]


class ECTDModuleAssessment(StrictModel):
    module_number: int = Field(ge=1, le=5)
    title: str
    available_evidence: list[str]
    missing_evidence: list[str]
    supporting_source_ids: list[str]
    completeness_ratio: float = Field(ge=0.0, le=1.0)


class RegulatoryCompletenessReport(StrictModel):
    drug_id: str
    regulatory_stage: RegulatoryStage
    regulatory_center: Literal["CDER", "CBER", "CDER_OR_CBER_PENDING"]
    verification_date: date
    applicable_forms: list[FDAFormSpec]
    applicable_guidances: list[GuidanceReference]
    ectd_modules: list[ECTDModuleAssessment]
    overall_documentation_completeness: float = Field(ge=0.0, le=1.0)
    active_cmc_or_crl_deficiencies: list[str]
    unresolved_questions: list[str]
    coupled_to_therapeutic_efficacy_probability: Literal[False] = False


def fda_framework_path() -> Path:
    try:
        return Path(str(files("fungis_bio_break").joinpath("data/fda_framework.yaml")))
    except (TypeError, FileNotFoundError):
        return Path(__file__).resolve().parents[3] / "registry" / "fda_framework.yaml"


@lru_cache(maxsize=1)
def load_fda_framework() -> dict[str, Any]:
    path = fda_framework_path()
    if not path.exists():
        path = Path(__file__).resolve().parents[3] / "registry" / "fda_framework.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def infer_regulatory_center(drug: CanonicalDrug) -> Literal["CDER", "CBER", "CDER_OR_CBER_PENDING"]:
    if any(o.modality == "live_biotherapeutic_product" for o in drug.microbial_origins):
        return "CBER"
    if any(a.upper().startswith(("BLA", "STN")) for a in drug.fda_application_numbers):
        return "CBER"
    if drug.fda_application_numbers:
        return "CDER"
    return "CDER_OR_CBER_PENDING"


def evaluate_fda_ectd_completeness(
    drug: CanonicalDrug,
    records: list[AssertionRecord],
    *,
    stage: RegulatoryStage = "NDA_BLA",
    verification_date: date,
) -> RegulatoryCompletenessReport:
    """Assess public evidence coverage across eCTD Modules 1-5 for `stage`."""

    fw = load_fda_framework()
    forms = [FDAFormSpec.model_validate(f) for f in fw["fda_forms"] if stage in f["applicable_stages"]]
    guidances = [GuidanceReference.model_validate(g) for g in fw["guidance_references"]]

    trials = [r for r in records if r.source in {"clinicaltrials-gov", "aact"}]
    pubs = [r for r in records if r.source in {"pubmed", "europe-pmc", "openalex", "crossref"}]
    approvals = [r for r in records if r.record_type in {"fda_approval", "fda_orange_book_product"}]
    labels = [r for r in records if r.record_type == "fda_spl_label"]
    enforcements = [r for r in records if r.record_type == "fda_enforcement"]
    crls = [r for r in records if r.record_type == "fda_crl"]

    deficiencies = [f"{r.source_record_id}: {r.attributes.get('reason_for_recall') or r.title}" for r in enforcements]
    deficiencies.extend(
        f"{r.source_record_id}: CRL ({', '.join(d['category'] for d in (r.attributes.get('deficiencies') or []))})"
        for r in crls
    )

    mod_assessments: list[ECTDModuleAssessment] = []
    unresolved: list[str] = []

    for mod in fw["ectd_modules"]:
        m_num = int(mod["module_number"])
        m_title = str(mod["title"])
        avail: list[str] = []
        miss: list[str] = []
        sids: list[str] = []

        if m_num == 1:
            if trials:
                avail.append("FDA Form 3674 ClinicalTrials.gov public registration anchor present")
                sids.extend(r.record_id for r in trials[:3])
            else:
                miss.append("ClinicalTrials.gov registration record (Form 3674 anchor)")
            if approvals or labels or crls or drug.fda_application_numbers:
                avail.append("Regional US prescribing / SPL / application / CRL correspondence record present")
                sids.extend(r.record_id for r in [*approvals, *labels, *crls][:3])
            elif stage in {"NDA_BLA", "POST_APPROVAL"}:
                miss.append("Public FDA approval or DailyMed/openFDA SPL package (Form 356h output)")

        elif m_num == 2:
            if pubs:
                avail.append(f"{len(pubs)} peer-reviewed clinical/scientific overview publication(s)")
                sids.extend(r.record_id for r in pubs[:3])
            else:
                miss.append("Published clinical/pharmacological overview synthesis")

        elif m_num == 3:
            if drug.microbial_origins or drug.biosynthetic_lineages:
                avail.append("Microbial producer/strain/scaffold lineage documented for Module 3 CMC")
            else:
                miss.append("Microbial producer, strain bank, or synthetic route specification")
            if drug.distinct_formulations:
                avail.append(f"Dosage form characterization ({len(drug.distinct_formulations)} formulation(s))")
            else:
                miss.append("Dosage form & route characterization")
            if enforcements:
                miss.append("Active FDA Module 3 CMC enforcement/recall requires remediation")
                sids.extend(r.record_id for r in enforcements)
                unresolved.append(f"Unresolved Module 3 CMC enforcement on {drug.canonical_name}: {deficiencies[0]}")

        elif m_num == 4:
            if drug.biosynthetic_lineages and any(b.target_gene_or_protein for b in drug.biosynthetic_lineages):
                avail.append("Molecular target & mechanism characterization (ICH M3(R2) pharmacology anchor)")
            else:
                miss.append("Target pharmacology & nonclinical safety summary")

        elif m_num == 5:
            p3 = [t for t in trials if "PHASE3" in str(t.attributes.get("phase") or "")]
            if trials:
                avail.append(f"{len(trials)} registered clinical study protocol(s) (ICH E6(R3) / E9(R1))")
                sids.extend(r.record_id for r in trials[:5])
            else:
                miss.append("Registered clinical study protocols")
            if stage in {"PRE_NDA", "NDA_BLA", "POST_APPROVAL"} and not p3:
                miss.append("Phase 3 pivotal clinical study record (ICH E3 CSR anchor)")
            if trials and not any(bool(t.attributes.get("has_results")) for t in trials) and not pubs:
                unresolved.append("No posted ClinicalTrials.gov resultsSection or peer-reviewed CSR summary found.")

        denom = len(avail) + len(miss)
        ratio = round(len(avail) / denom, 4) if denom > 0 else 1.0
        mod_assessments.append(
            ECTDModuleAssessment(
                module_number=m_num,
                title=m_title,
                available_evidence=avail,
                missing_evidence=miss,
                supporting_source_ids=list(dict.fromkeys(sids)),
                completeness_ratio=ratio,
            )
        )

    overall = round(sum(m.completeness_ratio for m in mod_assessments) / len(mod_assessments), 4)
    return RegulatoryCompletenessReport(
        drug_id=drug.drug_id,
        regulatory_stage=stage,
        regulatory_center=infer_regulatory_center(drug),
        verification_date=verification_date,
        applicable_forms=forms,
        applicable_guidances=guidances,
        ectd_modules=mod_assessments,
        overall_documentation_completeness=overall,
        active_cmc_or_crl_deficiencies=deficiencies,
        unresolved_questions=unresolved,
        coupled_to_therapeutic_efficacy_probability=False,
    )
