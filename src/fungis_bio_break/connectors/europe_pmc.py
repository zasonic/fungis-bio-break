"""Europe PMC literature discovery; search hits are not organism assertions."""

from __future__ import annotations

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord


class EuropePMCConnector(BaseConnector):
    source_id = "europe-pmc"
    api = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        escaped = name.replace('"', "")
        params = {
            "query": f'TITLE_ABS:"{escaped}"',
            "format": "json",
            "pageSize": min(limit, 100),
            "resultType": "core",
        }
        payload, prov = self._request_json(ctx, "GET", self.api, label="literature-search", query=params, params=params)
        records = []
        for item in payload.get("resultList", {}).get("result", []):
            native_source = item.get("source", "MED")
            native_id = item.get("id") or item.get("pmid") or item.get("doi")
            if not native_id:
                continue
            records.append(
                AssertionRecord(
                    record_id=f"europe-pmc:{native_source}:{native_id}",
                    source=self.source_id,
                    source_record_id=str(native_id),
                    record_type="literature",
                    title=item.get("title"),
                    source_url=f"https://europepmc.org/article/{native_source}/{native_id}",
                    taxa=[],
                    attributes={
                        key: item.get(key)
                        for key in (
                            "authorString",
                            "journalTitle",
                            "pubYear",
                            "doi",
                            "pmid",
                            "pmcid",
                            "pubTypeList",
                            "isOpenAccess",
                            "inEPMC",
                            "hasTextMinedTerms",
                        )
                        if item.get(key) is not None
                    },
                    provenance=prov,
                )
            )
        hit_count = payload.get("hitCount")
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            message=(
                f"Europe PMC reports {hit_count} hits; requested {limit}, per-request cap 100; "
                "a search hit does not establish a biological association"
            ),
        )
