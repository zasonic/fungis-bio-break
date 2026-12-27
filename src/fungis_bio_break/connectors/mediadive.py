"""MediaDive REST API lookup connector for standardized microbial cultivation media.

Supports lookup by medium ID (e.g. '1' or 'medium:1'), culture collection number
('ccno:DSM 1'), or BacDive ID ('bacdive:7142'). Preserves nested solutions,
ingredients, and organism domain labels without flattening.
"""

from __future__ import annotations

from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, TaxonAssertion

DOMAIN_LABELS = {
    "B": "Bacteria",
    "A": "Archaea",
    "F": "Fungi",
    "Y": "Yeast",
    "PH": "Phage",
}


class MediaDiveConnector(BaseConnector):
    source_id = "mediadive"
    api = "https://mediadive.dsmz.de/rest"

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip()
        lower = raw.lower()
        if lower.startswith("ccno:"):
            return self._lookup_strain("ccno", raw.split(":", 1)[1].strip(), limit, ctx)
        if lower.startswith("bacdive:"):
            return self._lookup_strain("bacdive", raw.split(":", 1)[1].strip(), limit, ctx)
        medium_id = raw.split(":", 1)[1].strip() if lower.startswith("medium:") else raw
        return self._lookup_medium(medium_id, ctx)

    def _lookup_medium(self, medium_id: str, ctx: CollectionContext) -> ConnectorResult:
        encoded = quote(medium_id, safe="")
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/medium/{encoded}",
            label="medium-recipe",
            query={"medium_id": medium_id},
        )
        data = payload.get("data", payload) if isinstance(payload, dict) else {}
        medium = data.get("medium") if isinstance(data, dict) else None
        if not isinstance(medium, dict) or not medium.get("id"):
            if payload == {} or data == {}:
                return ConnectorResult(
                    records=[],
                    request_urls=[prov.request_url],
                    message=f"MediaDive returned no recipe for medium '{medium_id}'",
                )
            raise ConnectorError(
                "invalid_response",
                "MediaDive medium payload lacks required medium.id; no record was fabricated",
                request_urls=[prov.request_url],
            )
        native_id = str(medium["id"])
        record = AssertionRecord(
            record_id=f"mediadive:medium:{native_id}",
            source=self.source_id,
            source_record_id=native_id,
            record_type="cultivation_medium",
            title=medium.get("name") or f"MediaDive medium {native_id}",
            source_url=medium.get("link") or f"https://mediadive.dsmz.de/medium/{native_id}",
            taxa=[],
            attributes={
                "medium": medium,
                "solutions": data.get("solutions", []),
                "min_pH": medium.get("min_pH"),
                "max_pH": medium.get("max_pH"),
                "complex_medium": medium.get("complex_medium"),
                "source_collection": medium.get("source"),
            },
            provenance=prov,
        )
        return ConnectorResult(
            records=[record],
            request_urls=[prov.request_url],
            message="MediaDive cultivation recipe; a recipe does not assert universal growth across a taxon",
        )

    def _lookup_strain(
        self,
        lookup_type: str,
        value: str,
        limit: int,
        ctx: CollectionContext,
    ) -> ConnectorResult:
        encoded = quote(value, safe="")
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/strain/{lookup_type}/{encoded}",
            label=f"strain-{lookup_type}",
            query={"lookup_type": lookup_type, "identifier": value},
        )
        data = payload.get("data", payload) if isinstance(payload, dict) else payload
        entries = data if isinstance(data, list) else [data] if isinstance(data, dict) and data else []
        records: list[AssertionRecord] = []
        for item in entries[:limit]:
            if not isinstance(item, dict):
                continue
            strain_id = item.get("id") or item.get("ccno") or value
            species = item.get("species")
            domain_code = item.get("domain")
            taxa = (
                [
                    TaxonAssertion(
                        scientific_name=str(species),
                        source=self.source_id,
                    )
                ]
                if species
                else []
            )
            records.append(
                AssertionRecord(
                    record_id=f"mediadive:strain:{strain_id}",
                    source=self.source_id,
                    source_record_id=str(strain_id),
                    record_type="strain_media",
                    title=f"MediaDive strain {item.get('ccno') or strain_id}",
                    source_url=f"https://mediadive.dsmz.de/strains/{strain_id}",
                    taxa=taxa,
                    attributes={
                        "ccno": item.get("ccno"),
                        "bacdive_id": item.get("bacdive_id"),
                        "domain_code": domain_code,
                        "domain": DOMAIN_LABELS.get(str(domain_code), domain_code) if domain_code else None,
                        "media": item.get("media", []),
                    },
                    provenance=prov,
                )
            )
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=len(entries) <= limit,
            message=f"MediaDive returned {len(records)} strain cultivation records; native domain labels preserved",
        )
