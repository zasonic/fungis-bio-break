"""Current GBIF v2 taxon matching and v1 occurrence search."""

from __future__ import annotations

import os
from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord, TaxonAssertion

# GBIF's current cross-checklist taxonomy API requires an explicit checklist scope.
DEFAULT_CHECKLIST_KEY = "7ddf754f-d193-4cc9-b351-99906754a03b"


def _match_taxon(payload: dict[str, Any], checklist_key: str) -> TaxonAssertion:
    usage = payload.get("usage", {})
    diagnostics = payload.get("diagnostics", {})
    key = usage.get("key")
    return TaxonAssertion(
        scientific_name=usage.get("name") or usage.get("canonicalName") or "unresolved",
        source="gbif",
        source_taxon_id=str(key) if key is not None else None,
        rank=usage.get("rank"),
        status=usage.get("status"),
        match_type=diagnostics.get("matchType"),
        confidence=(float(diagnostics["confidence"]) if diagnostics.get("confidence") is not None else None),
        gbif_usage_key=str(key) if key is not None else None,
        gbif_checklist_key=checklist_key,
    )


def _occurrence_taxon(item: dict[str, Any]) -> TaxonAssertion:
    key = item.get("taxonKey")
    return TaxonAssertion(
        scientific_name=item.get("scientificName") or "unresolved",
        source="gbif",
        source_taxon_id=str(key) if key is not None else None,
        rank=item.get("taxonRank"),
        status=item.get("taxonomicStatus"),
        gbif_usage_key=str(key) if key is not None else None,
    )


def _has_kingdom(payload: dict[str, Any], kingdom: str) -> bool:
    # GBIF checklists can place Bacteria and Archaea at DOMAIN while Fungi is a KINGDOM.
    return any(
        item.get("rank") in {"KINGDOM", "DOMAIN"} and item.get("name", "").casefold() == kingdom.casefold()
        for item in payload.get("classification", [])
    )


def _requested_kingdom(ctx: CollectionContext) -> str:
    return str(ctx.options.get("gbif_kingdom", "Fungi"))


class GBIFConnector(BaseConnector):
    source_id = "gbif"
    match_api = "https://api.gbif.org/v2/species/match"
    occurrence_api = "https://api.gbif.org/v1/occurrence/search"

    @staticmethod
    def checklist_key() -> str:
        return os.getenv("FBB_GBIF_CHECKLIST_KEY", DEFAULT_CHECKLIST_KEY)

    def resolve(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        del limit  # species/match returns one candidate match, not a result list
        checklist_key = self.checklist_key()
        kingdom = _requested_kingdom(ctx)
        params = {"scientificName": name, "checklistKey": checklist_key}
        payload, prov = self._request_json(
            ctx, "GET", self.match_api, label="species-match-v2", query=params, params=params
        )
        usage = payload.get("usage", {})
        diagnostics = payload.get("diagnostics", {})
        if diagnostics.get("matchType") == "NONE" or not usage.get("key"):
            return ConnectorResult(request_urls=[prov.request_url], message="GBIF returned no match")
        if not _has_kingdom(payload, kingdom):
            return ConnectorResult(
                request_urls=[prov.request_url],
                message=f"GBIF candidate was not classified under {kingdom} in the selected checklist",
            )
        key = str(usage["key"])
        record = AssertionRecord(
            record_id=f"gbif:{checklist_key}:{key}",
            source=self.source_id,
            source_record_id=key,
            record_type="taxon_match",
            title=usage.get("name"),
            # Legacy GBIF species routes require numeric backbone keys; v2 checklist-scoped
            # alphanumeric keys do not have a verified equivalent landing route.
            source_url=None,
            taxa=[_match_taxon(payload, checklist_key)],
            attributes={"match": payload, "checklistKey": checklist_key, "requestedKingdom": kingdom},
            provenance=prov,
        )
        return ConnectorResult(
            records=[record],
            request_urls=[prov.request_url],
            message="Candidate match only; GBIF v2 usage keys are checklist-scoped and may be alphanumeric",
        )

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        # Independent name-based occurrence search: chaining a v2 checklist-scoped usage key
        # into the legacy occurrence index has not been assumed to be a valid crosswalk.
        commercial_only = bool(ctx.options.get("commercial_safe"))
        occurrence_params: dict[str, Any] = {
            "scientific_name": name,
            "kingdom": _requested_kingdom(ctx),
            "limit": min(limit, 300),
            "offset": 0,
        }
        if commercial_only:
            occurrence_params["license"] = ["CC0_1_0", "CC_BY_4_0"]
        payload, prov = self._request_json(
            ctx,
            "GET",
            self.occurrence_api,
            label="occurrence-search",
            query=occurrence_params,
            params=occurrence_params,
        )
        from fungis_bio_break.rights import is_gbif_license_commercial_safe

        records = []
        for item in payload.get("results", []):
            if commercial_only and not is_gbif_license_commercial_safe(item.get("license")):
                continue
            key = str(item["key"])
            media = [
                {
                    field: medium.get(field)
                    for field in ("type", "format", "identifier", "license", "creator", "publisher")
                    if medium.get(field) is not None
                }
                for medium in item.get("media", [])
                if not commercial_only or is_gbif_license_commercial_safe(medium.get("license"))
            ]
            attributes = {
                "requestedKingdom": occurrence_params["kingdom"],
                **{
                    key_name: item.get(key_name)
                    for key_name in (
                        "kingdom",
                        "basisOfRecord",
                        "eventDate",
                        "year",
                        "countryCode",
                        "decimalLatitude",
                        "decimalLongitude",
                        "coordinateUncertaintyInMeters",
                        "datasetKey",
                        "publishingOrgKey",
                        "institutionCode",
                        "collectionCode",
                        "catalogNumber",
                        "occurrenceID",
                        "occurrenceStatus",
                        "acceptedScientificName",
                        "typeStatus",
                        "license",
                    )
                    if item.get(key_name) is not None
                },
            }
            if media:
                attributes["media"] = media
            records.append(
                AssertionRecord(
                    record_id=f"gbif:{key}",
                    source=self.source_id,
                    source_record_id=key,
                    record_type="occurrence",
                    title=item.get("scientificName"),
                    source_url=f"https://www.gbif.org/occurrence/{key}",
                    taxa=[_occurrence_taxon(item)],
                    attributes=attributes,
                    provenance=prov,
                )
            )
        total = payload.get("count")
        message = (
            f"GBIF reports {total} matching occurrences; this run retrieved {len(records)}. "
            "Occurrence taxonomy keys are retained separately from v2 checklist matches."
        )
        return ConnectorResult(records=records, request_urls=[prov.request_url], message=message)
