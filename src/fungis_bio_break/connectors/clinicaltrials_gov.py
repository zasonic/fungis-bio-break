"""ClinicalTrials.gov API v2 connector with bitemporal date fields and PICOTS modules."""

from __future__ import annotations

import re
from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

NCT_RE = re.compile(r"^NCT\d{8}$", re.IGNORECASE)
BASE_URL = "https://clinicaltrials.gov/api/v2/studies"


class ClinicalTrialsGovConnector(BaseConnector):
    source_id = "clinicaltrials-gov"

    def _study_to_record(self, study: dict[str, Any], provenance: Provenance) -> AssertionRecord | None:
        proto = study.get("protocolSection") or {}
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
                "has_results": bool(study.get("hasResults")),
                "conditions": cond_mod.get("conditions") or [],
                "interventions": interventions,
                "arms": arms,
                "primary_outcomes": out_mod.get("primaryOutcomes") or [],
                "secondary_outcomes": out_mod.get("secondaryOutcomes") or [],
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
