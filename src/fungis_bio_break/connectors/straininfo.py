"""StrainInfo v2 API connector for microbial strain and deposit identity resolution.

Strain-level SI-IDs are preserved separately from deposit-level SI-DPs and culture
collection numbers, along with versioned strain DOIs for reproducibility.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance, TaxonAssertion


class StrainInfoConnector(BaseConnector):
    source_id = "straininfo"
    api = "https://api.straininfo.dsmz.de/v2"
    page_cap = 100

    def _normalize_strain(self, item: dict[str, Any], prov: Provenance) -> AssertionRecord:
        strain = item.get("strain", item) if isinstance(item, dict) else {}
        si_id = strain.get("siID")
        if si_id is None:
            si_id = strain.get("id") if strain.get("id") is not None else strain.get("si_id")
        if si_id is None:
            raise ConnectorError(
                "invalid_response",
                "StrainInfo record lacks required strain siID; no record was fabricated",
                request_urls=[prov.request_url],
            )
        si_id_str = str(si_id)
        doi = strain.get("doi")
        taxon = strain.get("taxon") or {}
        scientific_name = taxon.get("name")
        ncbi_id = taxon.get("ncbi")
        ncbi_int = (
            int(ncbi_id)
            if isinstance(ncbi_id, int) or (isinstance(ncbi_id, str) and ncbi_id.isdigit())
            else None
        )
        taxa = (
            [
                TaxonAssertion(
                    scientific_name=str(scientific_name),
                    source=self.source_id,
                    source_taxon_id=str(ncbi_int) if ncbi_int is not None else None,
                    ncbi_taxon_id=ncbi_int,
                )
            ]
            if scientific_name
            else []
        )
        relation = strain.get("relation") or {}
        deposits = relation.get("deposit") or strain.get("deposits") or []
        designations = relation.get("designation") or []
        return AssertionRecord(
            record_id=f"straininfo:SI-ID:{si_id_str}",
            source=self.source_id,
            source_record_id=f"SI-ID {si_id_str}",
            record_type="strain",
            title=f"SI-ID {si_id_str} ({scientific_name})" if scientific_name else f"SI-ID {si_id_str}",
            source_url=f"https://straininfo.dsmz.de/strain/{si_id_str}",
            taxa=taxa,
            attributes={
                "si_id": si_id,
                "doi": doi,
                "bacdive_id": strain.get("bdID"),
                "status": strain.get("status"),
                "type_strain": strain.get("typeStrain"),
                "taxon": taxon,
                "deposit_count": len(deposits) if isinstance(deposits, list) else None,
                "deposits": deposits,
                "designations": designations,
                "archive": strain.get("archive") or [],
                "sequences": strain.get("sequence") or strain.get("sequences") or [],
                "literature": strain.get("literature") or [],
                "category": strain.get("category"),
            },
            provenance=prov,
        )

    def _fetch_strains(
        self,
        si_ids: list[int | str],
        limit: int,
        ctx: CollectionContext,
        *,
        search_urls: list[str],
        total_found: int,
    ) -> ConnectorResult:
        selected = [str(i) for i in si_ids[: min(limit, self.page_cap)]]
        if not selected:
            return ConnectorResult(
                records=[],
                request_urls=search_urls,
                complete=True,
                message="StrainInfo returned 0 matching strain IDs; empty results do not imply biological absence",
            )
        joined = ",".join(selected)
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/data/strain/max/{joined}",
            label="strain-detail",
            query={"si_ids": selected},
        )
        urls = [*search_urls, prov.request_url]
        items = payload if isinstance(payload, list) else [payload] if isinstance(payload, dict) and payload else []
        records = [self._normalize_strain(item, prov) for item in items if isinstance(item, dict)]
        returned_ids = {str(r.attributes.get("si_id")) for r in records}
        missing_ids = [sid for sid in selected if sid not in returned_ids]
        complete = (not missing_ids) and (total_found <= len(selected))
        return ConnectorResult(
            records=records,
            request_urls=urls,
            complete=complete,
            message=(
                f"StrainInfo matched {total_found} strain IDs; fetched {len(records)} of {len(selected)} requested "
                f"(cap {self.page_cap}); missing_ids={len(missing_ids)}; cite versioned strain DOIs"
            ),
        )

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        encoded = quote(name.strip(), safe="")
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/search/strain/tax_name/{encoded}",
            label="strain-search-taxon",
            query={"tax_name": name.strip()},
        )
        si_ids = payload if isinstance(payload, list) else []
        return self._fetch_strains(si_ids, limit, ctx, search_urls=[prov.request_url], total_found=len(si_ids))

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip()
        if raw.upper().startswith("SI-ID:"):
            raw = raw.split(":", 1)[1].strip()
        if raw.isdigit():
            return self._fetch_strains([raw], limit, ctx, search_urls=[], total_found=1)
        encoded = quote(raw, safe="")
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/search/strain/des/{encoded}",
            label="strain-search-designation",
            query={"designation": raw},
        )
        si_ids = payload if isinstance(payload, list) else []
        return self._fetch_strains(si_ids, limit, ctx, search_urls=[prov.request_url], total_found=len(si_ids))
