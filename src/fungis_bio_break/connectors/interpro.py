"""InterPro REST API connector for protein family, domain, and signature annotations.

Predicted domain/family annotations remain explicitly distinguished from direct
experimental evidence and organism assertions.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord


class InterProConnector(BaseConnector):
    source_id = "interpro"
    api = "https://www.ebi.ac.uk/interpro/api"

    def _normalize_entry(self, item: dict[str, Any], prov: Any) -> AssertionRecord | None:
        meta = item.get("metadata", item) if isinstance(item, dict) else {}
        accession = meta.get("accession")
        if not accession:
            return None
        name_field = meta.get("name")
        if isinstance(name_field, dict):
            title = name_field.get("name") or name_field.get("short") or str(accession)
        else:
            title = str(name_field) if name_field else str(accession)
        source_db = meta.get("source_database") or "interpro"
        return AssertionRecord(
            record_id=f"interpro:{accession}",
            source=self.source_id,
            source_record_id=str(accession),
            record_type="protein_family",
            title=title,
            source_url=f"https://www.ebi.ac.uk/interpro/entry/{source_db}/{accession}/",
            taxa=[],
            attributes={
                "accession": accession,
                "source_database": source_db,
                "type": meta.get("type"),
                "name": meta.get("name"),
                "integrated": meta.get("integrated"),
                "member_databases": meta.get("member_databases"),
                "go_terms": meta.get("go_terms", []),
                "proteins": item.get("proteins"),
            },
            provenance=prov,
        )

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        params = {
            "search": name.strip(),
            "page_size": min(limit, 100),
        }
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/entry/interpro/",
            label="entry-search",
            query=params,
            params=params,
        )
        results = payload.get("results", []) if isinstance(payload, dict) else []
        records = [rec for item in results[:limit] if (rec := self._normalize_entry(item, prov)) is not None]
        total = payload.get("count") if isinstance(payload, dict) else None
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=(total is None or total <= len(records)),
            message=(
                f"InterPro reports {total} matching entries; returned {len(records)} (per-request cap 100); "
                "entry keyword matches do not assert organism presence or direct experimental function"
            ),
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip().upper()
        if raw.startswith("IPR"):
            url = f"{self.api}/entry/interpro/{quote(raw, safe='')}/"
            payload, prov = self._request_json(ctx, "GET", url, label="entry-lookup", query={"accession": raw})
            rec = self._normalize_entry(payload, prov) if isinstance(payload, dict) else None
            return ConnectorResult(
                records=[rec] if rec else [],
                request_urls=[prov.request_url],
                message=(
                    "InterPro entry metadata; signature matches are computational predictions "
                    "unless experimentally verified"
                ),
            )
        if raw.startswith("PF"):
            url = f"{self.api}/entry/pfam/{quote(raw, safe='')}/"
            payload, prov = self._request_json(ctx, "GET", url, label="pfam-lookup", query={"accession": raw})
            rec = self._normalize_entry(payload, prov) if isinstance(payload, dict) else None
            return ConnectorResult(
                records=[rec] if rec else [],
                request_urls=[prov.request_url],
                message="InterPro Pfam member signature metadata",
            )
        params = {"page_size": min(limit, 100)}
        url = f"{self.api}/entry/interpro/protein/uniprot/{quote(raw, safe='')}/"
        payload, prov = self._request_json(
            ctx,
            "GET",
            url,
            label="protein-domains",
            query={"uniprot_accession": raw, **params},
            params=params,
        )
        results = payload.get("results", []) if isinstance(payload, dict) else []
        records = [rec for item in results[:limit] if (rec := self._normalize_entry(item, prov)) is not None]
        total = payload.get("count") if isinstance(payload, dict) else None
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=(total is None or total <= len(records)),
            message=(
                f"InterPro reports {total} entries for UniProt {raw}; returned {len(records)}; "
                "predicted annotations are not direct experimental evidence"
            ),
        )
