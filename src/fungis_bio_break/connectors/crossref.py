"""Crossref Works API connector for DOI provenance, retractions, corrections, and funding."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
NCT_INLINE_RE = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)
BASE_URL = "https://api.crossref.org/works"


class CrossrefConnector(BaseConnector):
    source_id = "crossref"

    def _extract_iso_date(self, item: dict[str, Any]) -> str | None:
        for field_name in ("published-online", "published-print", "published", "issued", "created"):
            block = item.get(field_name)
            if isinstance(block, dict):
                parts_outer = block.get("date-parts")
                if isinstance(parts_outer, list) and parts_outer and isinstance(parts_outer[0], list):
                    parts = [int(p) for p in parts_outer[0] if isinstance(p, int)]
                    if len(parts) == 3:
                        return f"{parts[0]:04d}-{parts[1]:02d}-{parts[2]:02d}"
                    if len(parts) == 2:
                        return f"{parts[0]:04d}-{parts[1]:02d}"
                    if len(parts) == 1:
                        return f"{parts[0]:04d}"
        return None

    def _work_to_record(self, item: dict[str, Any], provenance: Provenance) -> AssertionRecord | None:
        doi = str(item.get("DOI") or "").strip()
        if not doi:
            return None
        titles = item.get("title") or []
        title = str(titles[0]) if isinstance(titles, list) and titles else doi
        journals = item.get("container-title") or []
        journal = str(journals[0]) if isinstance(journals, list) and journals else ""

        updates = item.get("update-to") or []
        relation = item.get("relation") or {}
        is_retracted = False
        notes: list[str] = []
        for upd in updates:
            if isinstance(upd, dict):
                utype = str(upd.get("type") or "").lower()
                label = str(upd.get("label") or utype)
                notes.append(f"{label}->{upd.get('DOI')}")
                if "retract" in utype or "withdrawal" in utype:
                    is_retracted = True
        if isinstance(relation, dict) and ("is-retracted-by" in relation or "has-retraction" in relation):
            is_retracted = True
            notes.append("Crossref relation retraction flag present")

        funders = [str(f.get("name")) for f in (item.get("funder") or []) if isinstance(f, dict) and f.get("name")]
        nct_match = NCT_INLINE_RE.search(title)
        pub_date = self._extract_iso_date(item)

        return AssertionRecord(
            record_id=f"crossref:{doi.lower()}",
            source=self.source_id,
            source_record_id=doi,
            record_type="publication",
            title=title,
            source_url=f"https://doi.org/{doi}",
            taxa=[],
            attributes={
                "doi": doi,
                "journal": journal,
                "pub_date": pub_date,
                "public_date": pub_date,
                "publication_types": [str(item.get("type"))] if item.get("type") else [],
                "is_retracted": is_retracted,
                "correction_notes": "; ".join(notes),
                "funding_disclosures": funders,
                "is_referenced_by_count": item.get("is-referenced-by-count"),
                "linked_nct_id": nct_match.group(1).upper() if nct_match else None,
            },
            provenance=provenance,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "crossref identifier cannot be empty")
        if clean.lower().startswith("doi:"):
            clean = clean.split(":", 1)[1].strip()

        if DOI_RE.fullmatch(clean):
            encoded_doi = quote(clean, safe="")
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{BASE_URL}/{encoded_doi}",
                label="crossref-doi",
                query={"doi": clean},
            )
            msg = payload.get("message") if isinstance(payload, dict) else None
            rec = self._work_to_record(msg, prov) if isinstance(msg, dict) else None
            return ConnectorResult(records=[rec] if rec else [], request_urls=[prov.request_url], complete=True)

        return self.collect_taxon(clean, limit, ctx)

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = name.strip()
        if not clean:
            raise ConnectorError("invalid_query", "crossref query cannot be empty")
        rows = max(1, min(limit, 50))
        params = {"query.bibliographic": clean, "rows": str(rows)}
        payload, prov = self._request_json(
            ctx,
            "GET",
            BASE_URL,
            label="crossref-search",
            query=params,
            params=params,
        )
        msg = payload.get("message") if isinstance(payload, dict) else {}
        items = (msg or {}).get("items") or []
        records: list[AssertionRecord] = []
        for item in items[:limit]:
            if isinstance(item, dict):
                rec = self._work_to_record(item, prov)
                if rec is not None:
                    records.append(rec)
        total = (msg or {}).get("total-results")
        complete = total is None or len(records) >= int(total)
        return ConnectorResult(records=records, request_urls=[prov.request_url], complete=complete)
