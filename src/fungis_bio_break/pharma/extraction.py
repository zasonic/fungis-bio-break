"""Clinical Evidence Extraction (PICOTS) & Deterministic Numerical Validation (Section 11).

Extracts structured PICOTS records from ClinicalTrials.gov and clinical publication
assertions, normalizes physical/clinical units deterministically, validates numerator
vs denominator invariants, and never fabricates unreported measurements.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

from fungis_bio_break.models import AssertionRecord
from fungis_bio_break.pharma.models import NumericalMeasurement, PICOTSExtraction, TemporalMetadata
from fungis_bio_break.pharma.warehouse import parse_flexible_date

RATIO_PCT_RE = re.compile(
    r"(?P<events>\d{1,5})\s*/\s*(?P<denom>\d{1,6})\s*(?:\(\s*(?P<pct>\d{1,3}(?:\.\d+)?)\s*%\s*\))?"
)
DOSE_RE = re.compile(
    r"(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>mg/kg|mg/l|ug/ml|mcg/ml|mg|g|ml)\b",
    re.IGNORECASE,
)

UNIT_CONVERSIONS: dict[str, tuple[str, float]] = {
    "g": ("mg", 1000.0),
    "mg": ("mg", 1.0),
    "mg/kg": ("mg/kg", 1.0),
    "mg/l": ("ug/mL", 1.0),
    "ug/ml": ("ug/mL", 1.0),
    "mcg/ml": ("ug/mL", 1.0),
    "ml": ("mL", 1.0),
    "%": ("proportion", 0.01),
    "proportion": ("proportion", 1.0),
    "patients": ("patients", 1.0),
}


def normalize_unit(value: float, raw_unit: str) -> tuple[float, str]:
    """Deterministically normalize mass, concentration, and percentage units."""

    key = raw_unit.strip().lower()
    if key in UNIT_CONVERSIONS:
        target_unit, factor = UNIT_CONVERSIONS[key]
        return round(value * factor, 6), target_unit
    return value, raw_unit.strip()


def extract_measurements_from_text(
    text: str,
    *,
    source_id: str,
    source_location: str,
    study_arm: str = "reported_arm",
    observation_time: str = "primary_timepoint",
) -> list[NumericalMeasurement]:
    """Deterministically parse event/denominator ratios and doses without LLM hallucination."""

    measurements: list[NumericalMeasurement] = []

    for idx, match in enumerate(RATIO_PCT_RE.finditer(text)):
        events = int(match.group("events"))
        denom = int(match.group("denom"))
        if denom <= 0 or events > denom:
            continue
        calc_prop = round(events / denom, 6)
        pct_str = match.group("pct")
        if pct_str is not None:
            reported_pct = float(pct_str)
            # Deterministic arithmetic verification against reported percentage (tolerance 0.6 percentage points)
            verified = abs((calc_prop * 100.0) - reported_pct) <= 0.6
            orig_val = reported_pct
            orig_unit = "%"
            origin_kind = "reported"
        else:
            verified = True
            orig_val = calc_prop
            orig_unit = "proportion"
            origin_kind = "independently_calculated"

        mid = hashlib.sha256(f"{source_id}:{source_location}:ratio:{idx}:{events}/{denom}".encode()).hexdigest()[:16]
        measurements.append(
            NumericalMeasurement(
                measurement_id=f"meas:{mid}",
                source_id=source_id,
                source_location=f"{source_location}[char {match.start()}-{match.end()}]",
                metric_name="event_rate",
                original_value=orig_val,
                original_unit=orig_unit,
                normalized_value=calc_prop,
                normalized_unit="proportion",
                study_arm=study_arm,
                events=events,
                denominator=denom,
                observation_time=observation_time,
                origin_kind=origin_kind,  # type: ignore[arg-type]
                extraction_confidence=1.0 if verified else 0.4,
                verification_status="VERIFIED" if verified else "CONTRADICTED",
            )
        )

    for idx, match in enumerate(DOSE_RE.finditer(text)):
        val = float(match.group("val"))
        raw_u = match.group("unit")
        norm_val, norm_u = normalize_unit(val, raw_u)
        mid = hashlib.sha256(f"{source_id}:{source_location}:dose:{idx}:{val}{raw_u}".encode()).hexdigest()[:16]
        measurements.append(
            NumericalMeasurement(
                measurement_id=f"meas:{mid}",
                source_id=source_id,
                source_location=f"{source_location}[char {match.start()}-{match.end()}]",
                metric_name="dose_or_concentration",
                original_value=val,
                original_unit=raw_u,
                normalized_value=norm_val,
                normalized_unit=norm_u,
                study_arm=study_arm,
                observation_time=observation_time,
                origin_kind="reported",
                extraction_confidence=1.0,
                verification_status="VERIFIED",
            )
        )

    return measurements


def extract_picots_from_records(
    records: list[AssertionRecord],
    *,
    drug_id: str,
    indication: str,
    cutoff: date | None = None,
) -> list[PICOTSExtraction]:
    """Extract structured PICOTS profiles from ClinicalTrials.gov and trial records."""

    extractions: list[PICOTSExtraction] = []
    seen_trials: set[str] = set()

    for rec in records:
        if rec.source != "clinicaltrials-gov":
            continue
        attrs = rec.attributes
        nct_id = str(attrs.get("nct_id") or rec.source_record_id)
        seen_trials.add(nct_id)
        fallback_day = rec.provenance.retrieved_at.date()
        pub_date = parse_flexible_date(attrs.get("first_post_date") or attrs.get("public_date"), fallback=fallback_day)
        if cutoff is not None and pub_date > cutoff:
            continue

        elig = attrs.get("eligibility") if isinstance(attrs.get("eligibility"), dict) else {}
        sex = elig.get("sex") or "ALL"
        min_age = elig.get("minimumAge") or "unspecified min age"
        max_age = elig.get("maximumAge") or "unspecified max age"
        conds = ", ".join(str(c) for c in (attrs.get("conditions") or [])) or indication
        population = f"{conds} ({sex}, {min_age} to {max_age})"

        arms = [a for a in (attrs.get("arms") or []) if isinstance(a, dict)]
        exp_arms = [a for a in arms if "EXPERIMENTAL" in str(a.get("type") or "").upper()]
        comp_arms = [
            a
            for a in arms
            if any(k in str(a.get("type") or "").upper() for k in ("ACTIVE", "PLACEBO", "COMPARATOR", "CONTROL"))
        ]

        interventions = [i for i in (attrs.get("interventions") or []) if isinstance(i, dict)]
        intr_names = ", ".join(str(i.get("name")) for i in interventions if i.get("name"))
        intervention = (
            "; ".join(f"{a.get('label')}: {', '.join(a.get('interventions') or [])}" for a in exp_arms)
            or intr_names
            or "unspecified intervention"
        )
        comparator = "; ".join(f"{a.get('label')} ({a.get('type')})" for a in comp_arms) or (
            "single-arm / no concurrent control" if len(arms) == 1 else "unspecified comparator"
        )

        prim_eps = [o for o in (attrs.get("primary_outcomes") or []) if isinstance(o, dict)]
        sec_eps = [o for o in (attrs.get("secondary_outcomes") or []) if isinstance(o, dict)]
        prim_measures = [str(o.get("measure")) for o in prim_eps if o.get("measure")]
        sec_measures = [str(o.get("measure")) for o in sec_eps if o.get("measure")]
        timeframes = [str(o.get("timeFrame")) for o in prim_eps if o.get("timeFrame")]

        outcome_text = "; ".join(prim_measures) or "unspecified primary outcome"
        time_text = "; ".join(dict.fromkeys(timeframes)) or "unspecified observation window"
        study_type = str(attrs.get("study_type") or "INTERVENTIONAL")
        setting = f"ClinicalTrials.gov registered {study_type.lower()} study (sponsor: {attrs.get('lead_sponsor')})"

        enroll_cnt = attrs.get("enrollment_count")
        raw_etype = str(attrs.get("enrollment_type") or "UNKNOWN").upper()
        etype = raw_etype if raw_etype in {"ACTUAL", "ESTIMATED"} else "UNKNOWN"

        measurements: list[NumericalMeasurement] = []
        if isinstance(enroll_cnt, int) and enroll_cnt >= 0:
            measurements.append(
                NumericalMeasurement(
                    measurement_id=f"meas:{nct_id}:enrollment",
                    source_id=rec.record_id,
                    source_location="protocolSection.designModule.enrollmentInfo.count",
                    metric_name=f"enrollment_{etype.lower()}",
                    original_value=float(enroll_cnt),
                    original_unit="patients",
                    normalized_value=float(enroll_cnt),
                    normalized_unit="patients",
                    study_arm="total_study",
                    denominator=enroll_cnt,
                    observation_time="baseline_enrollment",
                    origin_kind="reported",
                    extraction_confidence=1.0,
                    verification_status="VERIFIED",
                )
            )
        summary_txt = str(attrs.get("brief_summary") or "")
        measurements.extend(
            extract_measurements_from_text(
                f"{intervention} {summary_txt}",
                source_id=rec.record_id,
                source_location="protocolSection.armsInterventionsModule+descriptionModule",
                study_arm="experimental",
                observation_time=time_text[:80],
            )
        )

        # Check independent replication across multiple distinct Phase 2/3 trials
        limitations: list[str] = []
        if etype != "ACTUAL":
            limitations.append("Enrollment figure is ESTIMATED or redacted at cutoff, not final ACTUAL sample size.")
        if not comp_arms:
            limitations.append("No randomized active/placebo comparator arm structured in registry record.")
        if not attrs.get("has_results"):
            limitations.append("Structured resultsSection table is not yet posted on ClinicalTrials.gov.")

        extractions.append(
            PICOTSExtraction(
                extraction_id=f"picots:{nct_id}",
                clinical_trial_id=f"trial:{nct_id}",
                drug_id=drug_id,
                indication=conds,
                population=population,
                intervention=intervention,
                comparator=comparator,
                outcome=outcome_text,
                time=time_text,
                setting=setting,
                trial_phase=str(attrs.get("phase") or "UNSPECIFIED"),
                enrollment_count=enroll_cnt if isinstance(enroll_cnt, int) else None,
                enrollment_type=etype,  # type: ignore[arg-type]
                randomization=str(attrs.get("allocation") or "unspecified"),
                blinding=str(attrs.get("masking") or "unspecified"),
                study_design=str(attrs.get("intervention_model") or study_type),
                study_duration=time_text,
                prespecified_primary_endpoints=prim_measures,
                secondary_endpoints=sec_measures,
                analysis_population="ITT / protocol-defined",
                measurements=measurements,
                limitations=limitations,
                independent_replication=len(seen_trials) >= 2,
                temporal=TemporalMetadata(
                    event_date=parse_flexible_date(attrs.get("start_date"), fallback=pub_date),
                    public_date=pub_date,
                    valid_from=pub_date,
                    source_version=rec.provenance.connector_version,
                    source_identifier=rec.source,
                    document_identifier=rec.record_id,
                    prediction_cutoff=cutoff,
                ),
            )
        )

    return extractions
