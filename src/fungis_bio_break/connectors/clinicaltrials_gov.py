"""ClinicalTrials.gov API v2 connector with bitemporal date fields and PICOTS modules."""

from __future__ import annotations

import re
from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

NCT_RE = re.compile(r"^NCT\d{8}$", re.IGNORECASE)
PVAL_RE = re.compile(r"^\s*(?P<op><=|>=|<|>|=)?\s*(?P<val>\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*$", re.IGNORECASE)
BASE_URL = "https://clinicaltrials.gov/api/v2/studies"


def _try_float(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    cleaned = str(raw).strip().replace(",", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _try_int(raw: Any) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    cleaned = str(raw).strip().replace(",", "")
    if cleaned.isdigit():
        return int(cleaned)
    return None


def parse_pvalue_string(raw_p: Any) -> tuple[float | None, str | None]:
    """Deterministically parse reported p-value strings such as '<0.001', '= 0.042', or '>0.05'."""

    if raw_p is None:
        return None, None
    text = str(raw_p).strip()
    if not text:
        return None, None
    match = PVAL_RE.match(text)
    if not match:
        return None, None
    op = match.group("op") or "="
    try:
        val = float(match.group("val"))
    except ValueError:
        return None, None
    if not 0.0 <= val <= 1.0:
        return None, None
    return val, op


def _parse_outcome_measures(results_sec: dict[str, Any]) -> list[dict[str, Any]]:
    outcome_mod = results_sec.get("outcomeMeasuresModule") or {}
    raw_list = outcome_mod.get("outcomeMeasures") or []
    parsed_measures: list[dict[str, Any]] = []

    for om in raw_list:
        if not isinstance(om, dict):
            continue
        group_meta: dict[str, dict[str, Any]] = {}
        for grp in om.get("groups") or []:
            if isinstance(grp, dict) and grp.get("id"):
                gid = str(grp["id"])
                group_meta[gid] = {
                    "group_id": gid,
                    "title": grp.get("title") or gid,
                    "description": grp.get("description"),
                    "denominator": None,
                    "denominator_units": None,
                    "measurements": [],
                }

        for denom in om.get("denoms") or []:
            if not isinstance(denom, dict):
                continue
            d_unit = denom.get("units")
            for cnt in denom.get("counts") or []:
                if isinstance(cnt, dict) and cnt.get("groupId"):
                    gid = str(cnt["groupId"])
                    entry = group_meta.setdefault(
                        gid,
                        {
                            "group_id": gid,
                            "title": gid,
                            "description": None,
                            "denominator": None,
                            "denominator_units": None,
                            "measurements": [],
                        },
                    )
                    if entry["denominator"] is None:
                        entry["denominator"] = _try_int(cnt.get("value"))
                        entry["denominator_units"] = d_unit

        for cls in om.get("classes") or []:
            if not isinstance(cls, dict):
                continue
            cls_title = cls.get("title")
            for cat in cls.get("categories") or []:
                if not isinstance(cat, dict):
                    continue
                cat_title = cat.get("title")
                label_parts = [str(p) for p in (cls_title, cat_title) if p]
                meas_label = " / ".join(label_parts) if label_parts else (om.get("title") or "outcome_value")
                for meas in cat.get("measurements") or []:
                    if not isinstance(meas, dict) or not meas.get("groupId"):
                        continue
                    gid = str(meas["groupId"])
                    entry = group_meta.setdefault(
                        gid,
                        {
                            "group_id": gid,
                            "title": gid,
                            "description": None,
                            "denominator": None,
                            "denominator_units": None,
                            "measurements": [],
                        },
                    )
                    entry["measurements"].append(
                        {
                            "label": str(meas_label),
                            "value": meas.get("value"),
                            "numeric_value": _try_float(meas.get("value")),
                            "spread": _try_float(meas.get("spread")),
                            "lower_limit": _try_float(meas.get("lowerLimit")),
                            "upper_limit": _try_float(meas.get("upperLimit")),
                        }
                    )

        analyses: list[dict[str, Any]] = []
        for ana in om.get("analyses") or []:
            if not isinstance(ana, dict):
                continue
            p_num, p_op = parse_pvalue_string(ana.get("pValue"))
            sig_005: bool | None = None
            if p_num is not None:
                sig_005 = False if p_op in {">", ">="} else (p_num < 0.05)
            analyses.append(
                {
                    "group_ids": [str(g) for g in (ana.get("groupIds") or [])],
                    "group_description": ana.get("groupDescription"),
                    "tested_non_inferiority": ana.get("testedNonInferiority"),
                    "non_inferiority_type": ana.get("nonInferiorityType"),
                    "non_inferiority_comment": ana.get("nonInferiorityComment"),
                    "p_value_raw": ana.get("pValue"),
                    "p_value_numeric": p_num,
                    "p_value_operator": p_op,
                    "p_value_comment": ana.get("pValueComment"),
                    "statistically_significant_005": sig_005,
                    "statistical_method": ana.get("statisticalMethod"),
                    "statistical_comment": ana.get("statisticalComment"),
                    "param_type": ana.get("paramType"),
                    "param_value": _try_float(ana.get("paramValue")),
                    "ci_pct": _try_float(ana.get("ciPctValue")),
                    "ci_num_sides": ana.get("ciNumSides"),
                    "ci_lower": _try_float(ana.get("ciLowerLimit")),
                    "ci_upper": _try_float(ana.get("ciUpperLimit")),
                    "estimate_comment": ana.get("estimateComment"),
                }
            )

        parsed_measures.append(
            {
                "type": str(om.get("type") or "UNSPECIFIED").upper(),
                "title": om.get("title"),
                "description": om.get("description"),
                "time_frame": om.get("timeFrame"),
                "population_description": om.get("populationDescription"),
                "reporting_status": om.get("reportingStatus"),
                "param_type": om.get("paramType"),
                "dispersion_type": om.get("dispersionType"),
                "unit_of_measure": om.get("unitOfMeasure"),
                "groups": list(group_meta.values()),
                "analyses": analyses,
            }
        )
    return parsed_measures


def _parse_adverse_events_summary(results_sec: dict[str, Any]) -> list[dict[str, Any]]:
    ae_mod = results_sec.get("adverseEventsModule") or {}
    summary: list[dict[str, Any]] = []
    for grp in ae_mod.get("eventGroups") or []:
        if isinstance(grp, dict):
            summary.append(
                {
                    "group_id": grp.get("id"),
                    "title": grp.get("title"),
                    "serious_num_affected": _try_int(grp.get("seriousNumAffected")),
                    "serious_num_at_risk": _try_int(grp.get("seriousNumAtRisk")),
                    "other_num_affected": _try_int(grp.get("otherNumAffected")),
                    "other_num_at_risk": _try_int(grp.get("otherNumAtRisk")),
                    "deaths_num_affected": _try_int(grp.get("deathsNumAffected")),
                    "deaths_num_at_risk": _try_int(grp.get("deathsNumAtRisk")),
                }
            )
    return summary


class ClinicalTrialsGovConnector(BaseConnector):
    source_id = "clinicaltrials-gov"

    def _study_to_record(self, study: dict[str, Any], provenance: Provenance) -> AssertionRecord | None:
        proto = study.get("protocolSection") or {}
        results_sec = study.get("resultsSection") if isinstance(study.get("resultsSection"), dict) else {}
        ident = proto.get("identificationModule") or {}
        nct_id = str(ident.get("nctId") or "").strip().upper()
        if not nct_id:
            return None

        status_mod = proto.get("statusModule") or {}
        sponsor_mod = proto.get("sponsorCollaboratorsModule") or {}
        design_mod = proto.get("designModule") or {}
        cond_mod = proto.get("conditionsModule") or {}
        arms_mod = proto.get("armsInterventionsModule") or {}
        out_mod = proto.get("outcomesModule") or {}
        elig_mod = proto.get("eligibilityModule") or {}
        desc_mod = proto.get("descriptionModule") or {}

        design_info = design_mod.get("designInfo") or {}
        masking_info = design_info.get("maskingInfo") or {}
        enroll_info = design_mod.get("enrollmentInfo") or {}
        phases = design_mod.get("phases") or []
        phase_str = "/".join(str(p) for p in phases) if phases else "UNSPECIFIED"

        arms = []
        for arm in arms_mod.get("armGroups") or []:
            if isinstance(arm, dict):
                arms.append(
                    {
                        "label": arm.get("label"),
                        "type": arm.get("type"),
                        "description": arm.get("description"),
                        "interventions": arm.get("interventionNames") or [],
                    }
                )

        interventions = []
        for intr in arms_mod.get("interventions") or []:
            if isinstance(intr, dict):
                interventions.append(
                    {
                        "type": intr.get("type"),
                        "name": intr.get("name"),
                        "description": intr.get("description"),
                        "other_names": intr.get("otherNames") or [],
                    }
                )

        first_post = (status_mod.get("studyFirstPostDateStruct") or {}).get("date") or status_mod.get(
            "studyFirstSubmitDate"
        )
        last_post = (status_mod.get("lastUpdatePostDateStruct") or {}).get("date") or status_mod.get(
            "lastUpdateSubmitDate"
        )
        res_post = (status_mod.get("resultsFirstPostDateStruct") or {}).get("date") or status_mod.get(
            "resultsFirstSubmitDate"
        )
        start_date = (status_mod.get("startDateStruct") or {}).get("date")
        prim_comp = (status_mod.get("primaryCompletionDateStruct") or {}).get("date")
        comp_date = (status_mod.get("completionDateStruct") or {}).get("date")

        title = ident.get("officialTitle") or ident.get("briefTitle") or nct_id
        lead_sponsor = ((sponsor_mod.get("leadSponsor") or {}).get("name")) or "unspecified"
        outcome_measures = _parse_outcome_measures(results_sec) if results_sec else []
        adverse_event_summary = _parse_adverse_events_summary(results_sec) if results_sec else []

        return AssertionRecord(
            record_id=f"clinicaltrials-gov:{nct_id}",
            source=self.source_id,
            source_record_id=nct_id,
            record_type="clinical_trial",
            title=str(title),
            source_url=f"https://clinicaltrials.gov/study/{nct_id}",
            taxa=[],
            attributes={
                "nct_id": nct_id,
                "brief_title": ident.get("briefTitle"),
                "official_title": ident.get("officialTitle"),
                "lead_sponsor": lead_sponsor,
                "overall_status": status_mod.get("overallStatus"),
                "why_stopped": status_mod.get("whyStopped"),
                "study_type": design_mod.get("studyType"),
                "phase": phase_str,
                "allocation": design_info.get("allocation"),
                "intervention_model": design_info.get("interventionModel"),
                "primary_purpose": design_info.get("primaryPurpose"),
                "masking": masking_info.get("masking"),
                "enrollment_count": enroll_info.get("count"),
                "enrollment_type": enroll_info.get("type"),
                "start_date": start_date,
                "primary_completion_date": prim_comp,
                "completion_date": comp_date,
                "first_post_date": first_post,
                "results_first_post_date": res_post,
                "last_update_post_date": last_post,
                "public_date": first_post or last_post,
                "has_results": bool(study.get("hasResults") or outcome_measures),
                "conditions": cond_mod.get("conditions") or [],
                "interventions": interventions,
                "arms": arms,
                "primary_outcomes": out_mod.get("primaryOutcomes") or [],
                "secondary_outcomes": out_mod.get("secondaryOutcomes") or [],
                "outcome_measures": outcome_measures,
                "adverse_event_summary": adverse_event_summary,
                "eligibility": {
                    "sex": elig_mod.get("sex"),
                    "minimumAge": elig_mod.get("minimumAge"),
                    "maximumAge": elig_mod.get("maximumAge"),
                    "eligibilityCriteria": elig_mod.get("eligibilityCriteria"),
                },
                "brief_summary": desc_mod.get("briefSummary"),
            },
            provenance=provenance,
        )

    def _search(self, params: dict[str, Any], limit: int, label: str, ctx: CollectionContext) -> ConnectorResult:
        page_size = max(1, min(limit, 100))
        req_params = {**params, "pageSize": str(page_size), "countTotal": "true"}
        payload, provenance = self._request_json(
            ctx,
            "GET",
            BASE_URL,
            label=label,
            query=req_params,
            params=req_params,
        )
        studies = payload.get("studies") if isinstance(payload, dict) else []
        records: list[AssertionRecord] = []
        for study in (studies or [])[:limit]:
            if isinstance(study, dict):
                rec = self._study_to_record(study, provenance)
                if rec is not None:
                    records.append(rec)
        total = payload.get("totalCount") if isinstance(payload, dict) else None
        complete = total is None or len(records) >= int(total)
        return ConnectorResult(
            records=records,
            request_urls=[provenance.request_url],
            message=f"total_studies={total}" if total is not None else None,
            complete=complete,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "clinicaltrials-gov identifier cannot be empty")
        if NCT_RE.fullmatch(clean):
            nct = clean.upper()
            payload, provenance = self._request_json(
                ctx,
                "GET",
                f"{BASE_URL}/{nct}",
                label=f"study-{nct}",
                query={"nct_id": nct},
            )
            if not isinstance(payload, dict):
                return ConnectorResult(records=[], request_urls=[provenance.request_url])
            rec = self._study_to_record(payload, provenance)
            return ConnectorResult(
                records=[rec] if rec else [],
                request_urls=[provenance.request_url],
                complete=True,
            )

        if clean.lower().startswith("cond:"):
            return self._search({"query.cond": clean[5:].strip()}, limit, "search-condition", ctx)
        if clean.lower().startswith("term:"):
            return self._search({"query.term": clean[5:].strip()}, limit, "search-term", ctx)
        return self._search({"query.intr": clean}, limit, "search-intervention", ctx)

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = name.strip()
        if not clean:
            raise ConnectorError("invalid_query", "clinicaltrials-gov taxon/query cannot be empty")
        return self._search({"query.term": clean}, limit, "collect-taxon-trials", ctx)
