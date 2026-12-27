"""ChecklistBank API connector for versioned taxonomic checklist name resolution and lookup.

Defaults to dataset '3LR' (latest Catalogue of Life release alias on ChecklistBank) while
allowing callers to pin any ChecklistBank dataset key via options or `<datasetKey>:<taxonId>`.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance, TaxonAssertion

DEFAULT_DATASET_KEY = "3LR"


class ChecklistBankConnector(BaseConnector):
    source_id = "checklistbank"
    api = "https://api.checklistbank.org"
    page_cap = 100

    def _normalize_usage(
        self,
        item: dict[str, Any],
        default_dataset_key: str,
        prov: Provenance,
    ) -> AssertionRecord:
        usage = item.get("usage") if isinstance(item.get("usage"), dict) else item
        usage_id = usage.get("id") or item.get("id")
        if not usage_id:
            raise ConnectorError(
                "invalid_response",
                "ChecklistBank taxon usage lacks required 'id'; no record was fabricated",
                request_urls=[prov.request_url],
            )
        dataset_key = str(usage.get("datasetKey") or item.get("datasetKey") or default_dataset_key)
        usage_id_str = str(usage_id)
        name_obj = usage.get("name") if isinstance(usage.get("name"), dict) else {}
        scientific_name = (
            name_obj.get("scientificName")
            or usage.get("label")
            or item.get("label")
            or usage_id_str
        )
        rank = name_obj.get("rank") or usage.get("rank")
        status = usage.get("status")
        classification = item.get("classification") if isinstance(item.get("classification"), list) else []
        accepted_obj = usage.get("accepted") if isinstance(usage.get("accepted"), dict) else None

        return AssertionRecord(
            record_id=f"checklistbank:{dataset_key}:{usage_id_str}",
            source=self.source_id,
            source_record_id=f"{dataset_key}:{usage_id_str}",
            record_type="taxon",
            title=str(usage.get("label") or scientific_name),
            source_url=usage.get("link") or f"https://www.checklistbank.org/dataset/{dataset_key}/taxon/{usage_id_str}",
            taxa=[
                TaxonAssertion(
                    scientific_name=str(scientific_name),
                    source=self.source_id,
                    source_taxon_id=f"{dataset_key}:{usage_id_str}",
                    rank=str(rank) if rank else None,
                    status=str(status) if status else None,
                )
            ],
            attributes={
                "datasetKey": dataset_key,
                "usageId": usage_id_str,
                "label": usage.get("label"),
                "status": status,
                "scientificName": name_obj.get("scientificName"),
                "authorship": name_obj.get("authorship"),
                "rank": rank,
                "nomenclaturalCode": name_obj.get("code"),
                "parentId": usage.get("parentId"),
                "accepted": accepted_obj,
                "scrutinizer": usage.get("scrutinizer"),
                "scrutinizerDate": usage.get("scrutinizerDate"),
                "environments": usage.get("environments") or [],
                "classification": classification,
                "externalLink": usage.get("link"),
            },
            provenance=prov,
        )

    def resolve(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        cleaned = name.strip()
        if not cleaned:
            raise ConnectorError("invalid_query", "ChecklistBank scientific name cannot be blank")

        dataset_key = str(ctx.options.get("clb_dataset_key") or DEFAULT_DATASET_KEY).strip()
        page_limit = min(limit, self.page_cap)
        params: dict[str, Any] = {
            "q": cleaned,
            "type": "EXACT",
            "content": "SCIENTIFIC_NAME",
            "limit": page_limit,
        }
        url = f"{self.api}/dataset/{quote(dataset_key, safe='')}/nameusage/search"
        payload, prov = self._request_json(
            ctx,
            "GET",
            url,
            label="nameusage-search",
            query={"dataset_key": dataset_key, **params},
            params=params,
        )
        raw_results = payload.get("result") or [] if isinstance(payload, dict) else []
        total = payload.get("total") if isinstance(payload, dict) else None
        records = [
            self._normalize_usage(item, dataset_key, prov)
            for item in raw_results[:page_limit]
            if isinstance(item, dict)
        ]
        total_int = int(total) if isinstance(total, int) else len(raw_results)
        complete = (total_int <= len(records)) and (limit <= self.page_cap)
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=complete,
            message=(
                f"ChecklistBank dataset {dataset_key} returned {len(records)} of {total_int} exact usage match(es); "
                "hosted checklist concepts remain distinct from GBIF and NCBI Taxonomy"
            ),
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip()
        if not raw:
            raise ConnectorError("invalid_query", "ChecklistBank lookup identifier cannot be blank")

        if ":" in raw:
            dataset_key, taxon_id = (part.strip() for part in raw.split(":", 1))
        else:
            dataset_key = str(ctx.options.get("clb_dataset_key") or DEFAULT_DATASET_KEY).strip()
            taxon_id = raw

        if not dataset_key or not taxon_id:
            raise ConnectorError(
                "invalid_query",
                "ChecklistBank lookup expects '<datasetKey>:<taxonId>' or '<taxonId>'",
            )

        url = f"{self.api}/dataset/{quote(dataset_key, safe='')}/taxon/{quote(taxon_id, safe='')}"
        payload, prov = self._request_json(
            ctx,
            "GET",
            url,
            label="taxon-detail",
            query={"dataset_key": dataset_key, "taxon_id": taxon_id},
        )
        if not isinstance(payload, dict) or not payload:
            return ConnectorResult(
                records=[],
                request_urls=[prov.request_url],
                complete=True,
                message=f"ChecklistBank returned no taxon record for {dataset_key}:{taxon_id}",
            )
        record = self._normalize_usage(payload, dataset_key, prov)
        return ConnectorResult(
            records=[record][:limit],
            request_urls=[prov.request_url],
            complete=True,
            message=(
                f"ChecklistBank taxon {record.source_record_id} retrieved; "
                "verify the specific hosted dataset license before redistribution"
            ),
        )
