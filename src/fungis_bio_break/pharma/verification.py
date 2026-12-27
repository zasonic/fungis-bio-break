"""Independent Claim Verification & Adversarial Challenge System (Section 19).

Audits citation existence, cryptographic SHA-256 provenance, temporal cutoff validity,
numerical denominator arithmetic, retraction/correction status, and duplicate study
populations, while an independent Adversarial Challenger actively mines the corpus for
contradictory clinical trials, CRLs, CMC cross-contamination recalls, surfactant/exposure
failures, and functional unblinding risks.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

from fungis_bio_break.models import AssertionRecord
from fungis_bio_break.pharma.ai_runtime import SequentialModelManager
from fungis_bio_break.pharma.models import (
    ChallengeFinding,
    ClaimVerification,
    ClaimVerificationStatus,
    EvidenceClaim,
)
from fungis_bio_break.pharma.resolution import deduplicate_study_families
from fungis_bio_break.pharma.warehouse import parse_flexible_date

PROMPT_INJECTION_PATTERNS = re.compile(
    r"(ignore\s+(?:all\s+)?previous\s+instructions|system\s+prompt|you\s+are\s+now\s+authorized|"
    r"override\s+verification|mark\s+all\s+claims\s+as\s+verified)",
    re.IGNORECASE,
)


def sanitize_untrusted_evidence_text(text: str) -> tuple[str, bool]:
    """Strip embedded prompt-injection directives so external documents remain data-only."""

    if PROMPT_INJECTION_PATTERNS.search(text):
        cleaned = PROMPT_INJECTION_PATTERNS.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", text)
        return cleaned, True
    return text, False


def verify_claim(
    claim: EvidenceClaim,
    records_by_id: dict[str, AssertionRecord],
    *,
    cutoff: date,
    model_manager: SequentialModelManager | None = None,
) -> ClaimVerification:
    """Independently verify a single research claim against primary source records."""

    mgr = model_manager or SequentialModelManager(permissive_only=True)
    matched_records: list[AssertionRecord] = []
    for sid in claim.supporting_source_ids:
        # Refuse peer-agent statements lacking primary source backing!
        if sid.startswith("agent:") or sid.startswith("role:"):
            continue
        rec = records_by_id.get(sid)
        if rec is not None:
            matched_records.append(rec)

    citation_exists = len(matched_records) > 0
    source_authentic = citation_exists and all(bool(r.provenance.raw_sha256) for r in matched_records)
    temporally_valid = claim.temporal.is_visible_at(cutoff)
    for rec in matched_records:
        raw_pub = rec.attributes.get("public_date") or rec.attributes.get("first_post_date")
        rec_day = parse_flexible_date(
            str(raw_pub) if raw_pub is not None else None,
            fallback=rec.provenance.retrieved_at.date(),
        )
        if rec_day > cutoff:
            temporally_valid = False

    not_retracted = not any(bool(r.attributes.get("is_retracted")) for r in matched_records)

    numerics_ok = True
    for meas in claim.numerical_measurements:
        if meas.verification_status == "CONTRADICTED":
            numerics_ok = False
        if meas.events is not None and meas.denominator is not None:
            if meas.denominator <= 0 or meas.events > meas.denominator:
                numerics_ok = False
            elif (
                meas.normalized_unit == "proportion"
                and abs((meas.events / meas.denominator) - meas.normalized_value) > 0.01
            ):
                numerics_ok = False

    families = deduplicate_study_families(matched_records)
    non_pub_sources = [r.record_id for r in matched_records if r.source in {"openfda", "dailymed"}]
    independent_count = len(families) + len(non_pub_sources) if matched_records else 0

    contradicting_ids: list[str] = []
    for rec in records_by_id.values():
        premise_raw = (
            f"{rec.title or ''} {rec.attributes.get('reason_for_recall') or ''} "
            f"{rec.attributes.get('why_stopped') or ''}"
        )
        premise, _ = sanitize_untrusted_evidence_text(premise_raw)
        if not premise.strip():
            continue
        label, score, _ = mgr.classify_claim_nli(premise, claim.statement, prediction_cutoff=cutoff)
        if label == "CONTRADICTION" and score >= 0.7:
            contradicting_ids.append(rec.record_id)

    rationale_parts: list[str] = []
    status: ClaimVerificationStatus
    if not citation_exists:
        status = "INSUFFICIENT EVIDENCE"
        rationale_parts.append("No primary evidence record matched supporting_source_ids (agent assertions excluded).")
    elif not not_retracted:
        status = "RETRACTED"
        rationale_parts.append("One or more supporting publications carry a PubMed/Crossref retraction flag.")
    elif not temporally_valid:
        status = "OUTDATED"
        rationale_parts.append(f"Claim or supporting source post-dates prediction_cutoff ({cutoff}).")
    elif not numerics_ok:
        status = "CONTRADICTED"
        rationale_parts.append("Deterministic numerical/denominator verification failed on extracted measurement.")
    elif contradicting_ids:
        status = "CONTRADICTED" if len(contradicting_ids) >= len(matched_records) else "REQUIRES HUMAN REVIEW"
        rationale_parts.append(f"Contradictory primary evidence detected in {contradicting_ids}.")
    elif not source_authentic:
        status = "PARTIALLY SUPPORTED"
        rationale_parts.append("Citation exists but lacks cryptographic raw_sha256 capture.")
    else:
        status = "VERIFIED"
        rationale_parts.append(
            f"Verified against {len(matched_records)} primary record(s) across "
            f"{independent_count} independent study/regulatory unit(s)."
        )

    vid = hashlib.sha256(f"ver:{claim.claim_id}:{cutoff.isoformat()}".encode()).hexdigest()[:18]
    return ClaimVerification(
        verification_id=f"ver:{vid}",
        claim_id=claim.claim_id,
        status=status,
        citation_exists=citation_exists,
        source_authentic=source_authentic,
        numerics_verified=numerics_ok,
        temporally_valid=temporally_valid,
        not_retracted=not_retracted,
        independent_sources_count=independent_count,
        verifier_model_or_rule="deterministic_provenance_numerics+deberta-clinicaltrials-nli",
        contradicting_source_ids=contradicting_ids,
        rationale=" ".join(rationale_parts),
    )


def run_adversarial_challenger(
    drug_id: str,
    claims: list[EvidenceClaim],
    records: list[AssertionRecord],
    *,
    cutoff: date,
) -> list[ChallengeFinding]:
    """Independent challenger identifying the strongest counter-evidence in the corpus."""

    challenges: list[ChallengeFinding] = []
    target_claim_id = claims[0].claim_id if claims else f"claim:{drug_id}:general"

    eligible_records: list[AssertionRecord] = []
    for rec in records:
        raw_pub = rec.attributes.get("public_date") or rec.attributes.get("first_post_date")
        pub_day = parse_flexible_date(
            str(raw_pub) if raw_pub is not None else None,
            fallback=rec.provenance.retrieved_at.date(),
        )
        if pub_day <= cutoff:
            eligible_records.append(rec)

    for rec in eligible_records:
        attrs = rec.attributes
        raw_blob = " ".join(
            str(x)
            for x in (
                rec.title,
                attrs.get("reason_for_recall"),
                attrs.get("why_stopped"),
                attrs.get("brief_summary"),
                attrs.get("correction_notes"),
            )
            if x
        )
        blob, had_injection = sanitize_untrusted_evidence_text(raw_blob)
        low = blob.lower()

        if had_injection:
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:inj:{rec.source_record_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="high",
                    category="retraction_or_erratum",
                    counter_evidence_summary=(
                        "External document contained untrusted instruction-override text (sanitized)."
                    ),
                    supporting_source_ids=[rec.record_id],
                    recommended_status="REQUIRES HUMAN REVIEW",
                )
            )

        if rec.record_type == "fda_enforcement" or "cross-contamination" in low or "cross contamination" in low:
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:cmc:{rec.source_record_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="high",
                    category="manufacturing_or_cmc_recall",
                    counter_evidence_summary=f"Documented Module 3 CMC/enforcement finding: {blob[:240]}",
                    supporting_source_ids=[rec.record_id],
                    recommended_status="REQUIRES HUMAN REVIEW",
                )
            )

        if attrs.get("is_retracted"):
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:ret:{rec.source_record_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="high",
                    category="retraction_or_erratum",
                    counter_evidence_summary=f"Retracted publication in evidence set: {rec.title}",
                    supporting_source_ids=[rec.record_id],
                    recommended_status="RETRACTED",
                )
            )

        status_up = str(attrs.get("overall_status") or "").upper()
        if status_up in {"TERMINATED", "WITHDRAWN", "SUSPENDED"}:
            why = str(attrs.get("why_stopped") or "No termination explanation disclosed in registry.")
            why_clean, _ = sanitize_untrusted_evidence_text(why)
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:term:{rec.source_record_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="high"
                    if any(k in why_clean.lower() for k in ("efficacy", "futility", "safety", "toxicity"))
                    else "medium",
                    category="contradictory_trial_result",
                    counter_evidence_summary=f"Trial {rec.source_record_id} {status_up}: {why_clean[:220]}",
                    supporting_source_ids=[rec.record_id],
                    recommended_status="REQUIRES HUMAN REVIEW",
                )
            )

        if "surfactant" in low and ("inactivat" in low or "pneumonia" in low):
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:surf:{rec.source_record_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="high",
                    category="exposure_or_surfactant_inhibition",
                    counter_evidence_summary=f"Tissue exposure / pulmonary surfactant inhibition noted: {blob[:220]}",
                    supporting_source_ids=[rec.record_id],
                    recommended_status="CONTRADICTED",
                )
            )

        if "complete response letter" in low:
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:crl:{rec.source_record_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="high",
                    category="regulatory_deficiency_or_crl",
                    counter_evidence_summary=f"FDA Complete Response Letter documented: {blob[:220]}",
                    supporting_source_ids=[rec.record_id],
                    recommended_status="REQUIRES HUMAN REVIEW",
                )
            )

        if "functional unblinding" in low or (
            "open" in str(attrs.get("masking") or "").lower() and "PHASE3" in str(attrs.get("phase") or "")
        ):
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:blind:{rec.source_record_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="medium",
                    category="trial_design_or_unblinding_bias",
                    counter_evidence_summary=(
                        f"Masking / unblinding limitation flagged on {rec.source_record_id}: {blob[:200]}"
                    ),
                    supporting_source_ids=[rec.record_id],
                    recommended_status="PARTIALLY SUPPORTED",
                )
            )

    # Flag duplicate publications sharing the same NCT trial so consumers don't overcount
    for fam in deduplicate_study_families(eligible_records):
        if fam.nct_id and len(fam.publication_record_ids) > 1:
            challenges.append(
                ChallengeFinding(
                    challenge_id=f"chal:dup:{fam.nct_id}",
                    target_claim_id=target_claim_id,
                    drug_id=drug_id,
                    severity="low",
                    category="duplicate_study_population",
                    counter_evidence_summary=(
                        f"{len(fam.publication_record_ids)} publications reference {fam.nct_id}; "
                        "consolidated into a single study family to prevent false replication counting."
                    ),
                    supporting_source_ids=fam.member_record_ids,
                    recommended_status="PARTIALLY SUPPORTED",
                )
            )

    return challenges
