"""Multidimensional Pharmaceutical Success & Failure Taxonomy Engine (Section 13).

Assigns multi-label S01-S05 / F01-F12 / U01-U05 classifications from primary evidence
records while preserving failure scope (molecule vs indication vs dose vs assay/design
vs CMC vs commercial) and enforcing zero missing-outcome-as-failure classifications.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

from fungis_bio_break.models import AssertionRecord
from fungis_bio_break.pharma.models import CanonicalDrug, FailureScope, OutcomeClassification, OutcomeCode

NI_MARGIN_RE = re.compile(r"(?:>=|≥|>|at least)\s*(-?\d+(?:\.\d+)?)\s*%", re.IGNORECASE)

ACTIVE_TRIAL_STATUSES = frozenset(
    {"RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "ENROLLING_BY_INVITATION", "ACTIVE_AT_CUTOFF"}
)


def classify_program_outcomes(
    drug: CanonicalDrug,
    records: list[AssertionRecord],
    *,
    indication: str,
    as_of_date: date,
) -> list[OutcomeClassification]:
    """Derive multi-label S/F/U outcome classifications strictly from available primary records."""

    trials = [r for r in records if r.source in {"clinicaltrials-gov", "aact"}]
    approvals = [r for r in records if r.record_type in {"fda_approval", "fda_orange_book_product"}]
    labels = [r for r in records if r.record_type == "fda_spl_label"]
    enforcements = [r for r in records if r.record_type == "fda_enforcement"]
    crls = [r for r in records if r.record_type == "fda_crl"]
    pubs = [r for r in records if r.source in {"pubmed", "europe-pmc", "openalex", "crossref"}]

    if not records:
        cid = hashlib.sha256(f"{drug.drug_id}:{indication}:empty:{as_of_date}".encode()).hexdigest()[:16]
        return [
            OutcomeClassification(
                classification_id=f"out:{cid}",
                drug_id=drug.drug_id,
                indication=indication,
                codes=["U02"],
                failure_scope="UNRESOLVED_INVESTIGATION",
                evidence_status="missing_public_data",
                rationale=(
                    "Insufficient public evidence records retrieved as of cutoff date; never classified as failure."
                ),
                supporting_source_ids=[],
                as_of_date=as_of_date,
            )
        ]

    codes: list[OutcomeCode] = []
    supporting_ids: list[str] = []
    rationales: list[str] = []
    failure_scope: FailureScope = "NONE"

    # 1. Regulatory approvals (CDER Drugs@FDA, Orange Book, or CBER/DailyMed SPL for approved BLA/NDA)
    if approvals or (labels and drug.fda_application_numbers):
        codes.extend(["S01", "S02", "S03"])
        supporting_ids.extend(r.record_id for r in [*approvals, *labels][:4])
        rationales.append("Documented FDA marketing authorization / Orange Book / SPL prescribing record.")

    # 2. Clinical trial stage completion, pending status, and structured resultsSection analyses
    completed_trials = [t for t in trials if str(t.attributes.get("overall_status") or "").upper() == "COMPLETED"]
    active_trials = [
        t for t in trials if str(t.attributes.get("overall_status") or "").upper() in ACTIVE_TRIAL_STATUSES
    ]
    stopped_trials = [
        t
        for t in trials
        if str(t.attributes.get("overall_status") or "").upper() in {"TERMINATED", "WITHDRAWN", "SUSPENDED"}
    ]

    if completed_trials:
        if "S02" not in codes:
            codes.append("S02")
        supporting_ids.extend(t.record_id for t in completed_trials[:3])
        if len(completed_trials) >= 2 and any(t.attributes.get("has_results") for t in completed_trials):
            if "S04" not in codes:
                codes.append("S04")
        if len(completed_trials) >= 5 and ("S03" in codes):
            codes.append("S05")

    # 2b. Evaluate structured resultsSection.outcomeMeasuresModule PRIMARY analyses (p-values & NI margins)
    met_trial_ids: list[str] = []
    failed_trial_ids: list[str] = []
    for t_rec in trials:
        outcome_measures = [om for om in (t_rec.attributes.get("outcome_measures") or []) if isinstance(om, dict)]
        primary_oms = [om for om in outcome_measures if str(om.get("type") or "").upper() == "PRIMARY"]
        if not primary_oms:
            continue
        trial_met_primary = False
        trial_failed_primary = False
        failed_p_notes: list[str] = []
        met_p_notes: list[str] = []

        for om in primary_oms:
            om_title = str(om.get("title") or "primary endpoint")
            analyses = [a for a in (om.get("analyses") or []) if isinstance(a, dict)]
            if not analyses:
                continue
            om_sig_any = False
            om_nonsig_all = True
            saw_decision_signal = False
            for ana in analyses:
                ni_comment = str(ana.get("non_inferiority_comment") or "")
                comment_blob = " ".join(
                    str(x)
                    for x in (
                        ni_comment,
                        ana.get("statistical_comment"),
                        ana.get("p_value_comment"),
                        ana.get("estimate_comment"),
                    )
                    if x
                ).lower()
                explicit_fail_comment = any(
                    phrase in comment_blob
                    for phrase in (
                        "did not meet",
                        "not met",
                        "failed to demonstrate",
                        "failed to meet",
                        "not non-inferior",
                        "not noninferior",
                        "inferior to",
                    )
                )
                sig_flag = ana.get("statistically_significant_005")
                p_raw = ana.get("p_value_raw") or ana.get("p_value_numeric")
                ci_low = ana.get("ci_lower")
                ni_type = str(ana.get("non_inferiority_type") or "").upper()

                if explicit_fail_comment:
                    saw_decision_signal = True
                    om_nonsig_all = True
                    failed_p_notes.append(f"{t_rec.source_record_id} '{om_title[:50]}' ({comment_blob[:80]})")
                elif "NON_INFERIORITY" in ni_type and isinstance(ci_low, (int, float)):
                    margin_match = NI_MARGIN_RE.search(ni_comment)
                    if margin_match:
                        margin = float(margin_match.group(1))
                        saw_decision_signal = True
                        if float(ci_low) < margin:
                            om_nonsig_all = True
                            failed_p_notes.append(
                                f"{t_rec.source_record_id} '{om_title[:50]}' (CI lower {ci_low} < margin {margin}%)"
                            )
                        else:
                            om_sig_any = True
                            om_nonsig_all = False
                            met_p_notes.append(
                                f"{t_rec.source_record_id} '{om_title[:50]}' (CI lower {ci_low} >= margin {margin}%)"
                            )
                elif sig_flag is True:
                    saw_decision_signal = True
                    om_sig_any = True
                    om_nonsig_all = False
                    met_p_notes.append(f"{t_rec.source_record_id} '{om_title[:50]}' (p={p_raw})")
                elif sig_flag is False:
                    saw_decision_signal = True
                    failed_p_notes.append(f"{t_rec.source_record_id} '{om_title[:50]}' (p={p_raw})")

            if saw_decision_signal:
                if om_sig_any:
                    trial_met_primary = True
                elif om_nonsig_all:
                    trial_failed_primary = True

        if trial_met_primary:
            met_trial_ids.append(t_rec.source_record_id)
            if "S01" not in codes:
                codes.append("S01")
                supporting_ids.append(t_rec.record_id)
                rationales.append(
                    f"Structured resultsSection primary endpoint achieved: {'; '.join(met_p_notes[:2])}."
                )
        if trial_failed_primary and not trial_met_primary:
            failed_trial_ids.append(t_rec.source_record_id)
            if "F01" not in codes:
                codes.append("F01")
            if "F06" not in codes:
                codes.append("F06")
            if failure_scope == "NONE":
                failure_scope = "CLINICAL_ENDPOINT"
            supporting_ids.append(t_rec.record_id)
            rationales.append(
                "Structured resultsSection primary endpoint did not achieve statistical threshold: "
                f"{'; '.join(failed_p_notes[:2])}."
            )

    if met_trial_ids and failed_trial_ids and "F10" not in codes:
        codes.append("F10")
        rationales.append(
            f"Discordant pivotal replication: met ({', '.join(met_trial_ids[:2])}) vs "
            f"failed ({', '.join(failed_trial_ids[:2])})."
        )

    if active_trials:
        codes.append("U01")
        supporting_ids.extend(t.record_id for t in active_trials[:3])
        rationales.append(f"{len(active_trials)} clinical investigation(s) remain ongoing/pending as of {as_of_date}.")

    # 3. Inspect corpus text (including PubMed efetch XML abstracts & CRL excerpts) for F01-F12 mechanisms
    corpus_text = " ".join(
        " ".join(
            str(x)
            for x in (
                r.title,
                r.attributes.get("why_stopped"),
                r.attributes.get("reason_for_recall"),
                r.attributes.get("brief_summary"),
                r.attributes.get("abstract"),
                r.attributes.get("text_excerpt"),
            )
            if x
        )
        for r in [*trials, *enforcements, *crls, *pubs]
    ).lower()

    if enforcements or "cross-contamination" in corpus_text or "cross contamination" in corpus_text:
        codes.append("F08")
        failure_scope = "CMC_MANUFACTURING"
        supporting_ids.extend(r.record_id for r in enforcements[:2])
        rationales.append("Documented FDA Module 3 CMC / manufacturing cross-contamination or enforcement action.")

    if crls or "complete response letter" in corpus_text:
        if "F09" not in codes:
            codes.append("F09")
        supporting_ids.extend(r.record_id for r in crls[:2])
        for crl in crls:
            for df in crl.attributes.get("deficiencies") or []:
                if not isinstance(df, dict):
                    continue
                cat = str(df.get("category") or "")
                if cat == "CMC_MANUFACTURING" and "F08" not in codes:
                    codes.append("F08")
                elif cat == "CLINICAL_EFFICACY" and "F01" not in codes:
                    codes.append("F01")
                elif cat == "CLINICAL_SAFETY" and "F02" not in codes:
                    codes.append("F02")
                elif cat == "BIOSTATISTICS_DESIGN" and "F06" not in codes:
                    codes.append("F06")
        if failure_scope == "NONE":
            failure_scope = "REGULATORY_SUBMISSION"
        rationales.append("Documented FDA Complete Response Letter requiring additional regulatory evidence.")

    if "surfactant" in corpus_text and ("pneumonia" in corpus_text or "inactivat" in corpus_text):
        codes.extend(["F01", "F03"])
        failure_scope = "INDICATION"
        rationales.append("Indication-specific pulmonary surfactant inactivation causing inadequate alveolar exposure.")

    for st in stopped_trials:
        why = str(st.attributes.get("why_stopped") or "").lower()
        supporting_ids.append(st.record_id)
        if not why.strip():
            codes.append("U04")
            if failure_scope == "NONE":
                failure_scope = "UNRESOLVED_INVESTIGATION"
            rationales.append(f"Trial {st.source_record_id} stopped without a disclosed reason in registry.")
            continue
        if any(k in why for k in ("enroll", "accrual", "recruit")):
            codes.append("F04")
            failure_scope = "TRIAL_DESIGN"
            rationales.append(f"Enrollment/accrual failure on {st.source_record_id}: {why[:120]}")
        elif any(k in why for k in ("adverse", "safety", "toxic")):
            codes.append("F02")
            failure_scope = "MOLECULE"
            rationales.append(f"Safety/adverse clinical finding on {st.source_record_id}: {why[:120]}")
        elif any(k in why for k in ("business", "commercial", "strategic", "sponsor decision", "administrative")):
            codes.append("F07")
            if failure_scope == "NONE":
                failure_scope = "COMMERCIAL_DECISION"
            rationales.append(f"Commercial/strategic discontinuation on {st.source_record_id}: {why[:120]}")
        elif any(
            k in why
            for k in (
                "futility",
                "efficacy",
                "lack of benefit",
                "did not meet",
                "non-inferiority",
                "noninferiority",
            )
        ):
            codes.append("F01")
            if completed_trials:
                codes.append("F10")
            if failure_scope == "NONE":
                failure_scope = "INDICATION"
            rationales.append(f"Efficacy/futility failure on {st.source_record_id}: {why[:120]}")
        else:
            codes.append("U05")
            rationales.append(f"Inconclusive stop note on {st.source_record_id}: {why[:120]}")

    negative_abstract_phrases = (
        "did not meet",
        "failed to demonstrate non-inferiority",
        "failed to demonstrate noninferiority",
        "failed to meet the criteria for noninferiority",
        "failed to meet the criteria for non-inferiority",
        "failed to meet the primary endpoint",
        "failed to achieve the primary endpoint",
        "did not achieve statistical significance",
        "no statistically significant difference",
    )
    if any(phrase in corpus_text for phrase in negative_abstract_phrases):
        if "F01" not in codes:
            codes.append("F01")
        if any(p in corpus_text for p in ("statistical significance", "statistically significant")):
            if "F06" not in codes:
                codes.append("F06")
        if "S01" in codes or completed_trials:
            if "F10" not in codes:
                codes.append("F10")
        if failure_scope == "NONE":
            failure_scope = "INDICATION"
        supporting_ids.extend(p.record_id for p in pubs if p.attributes.get("abstract"))
        rationales.append("Published or registered primary endpoint non-achievement documented in corpus/abstract.")

    if "functional unblinding" in corpus_text or "assay misclassification" in corpus_text:
        if "F05" not in codes:
            codes.append("F05")
        if failure_scope == "NONE":
            failure_scope = "TRIAL_DESIGN"
        rationales.append("Trial design, diagnostic assay, or functional unblinding limitation documented.")

    # Conflicting evidence check when both S01/S03 and F01/F08/F09/F10 coexist
    has_s = any(c.startswith("S") for c in codes)
    has_f = any(c.startswith("F") for c in codes)
    if has_s and has_f and "U03" not in codes:
        codes.append("U03")

    if not codes:
        # Completed or registered studies whose outcomes are not yet posted -> U01/U02, NEVER F*!
        codes.append("U01" if trials else "U02")
        evidence_status = "pending" if trials else "missing_public_data"
        failure_scope = "UNRESOLVED_INVESTIGATION"
        rationales.append(
            "Clinical outcome results are pending or undisclosed; classified U01/U02 per non-failure rule."
        )
    else:
        evidence_status = "conflicting" if (has_s and has_f) else ("documented" if (has_s or has_f) else "pending")

    dedup_codes: list[OutcomeCode] = list(dict.fromkeys(codes))
    dedup_sources = list(dict.fromkeys(supporting_ids))
    cid = hashlib.sha256(f"{drug.drug_id}:{indication}:{','.join(dedup_codes)}:{as_of_date}".encode()).hexdigest()[:16]

    return [
        OutcomeClassification(
            classification_id=f"out:{cid}",
            drug_id=drug.drug_id,
            indication=indication,
            codes=dedup_codes,
            failure_scope=failure_scope,
            evidence_status=evidence_status,  # type: ignore[arg-type]
            rationale=" ".join(rationales) or "Derived from primary clinical and regulatory records.",
            supporting_source_ids=dedup_sources,
            as_of_date=as_of_date,
        )
    ]
