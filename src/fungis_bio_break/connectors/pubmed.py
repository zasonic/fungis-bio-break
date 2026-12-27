"""NCBI PubMed E-utilities connector capturing clinical trial metadata and retraction flags."""

from __future__ import annotations

import re
from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

NCT_INLINE_RE = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)
BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


class PubMedConnector(BaseConnector):
    source_id = "pubmed"

    def _summary_to_record(self, pmid: str, item: dict[str, Any], provenance: Provenance) -> AssertionRecord | None:
        if not isinstance(item, dict) or not item.get("title"):
            return None
        title = str(item.get("title") or "").strip()
        pubtypes = [str(p) for p in (item.get("pubtype") or [])]
        low_types = {p.lower() for p in pubtypes}
        is_retracted = bool(
            {"retracted publication", "retraction of publication"} & low_types or "retracted:" in title.lower()
        )
        correction_notes = "; ".join(
            p for p in pubtypes if "erratum" in p.lower() or "retract" in p.lower() or "comment" in p.lower()
        )

        doi: str | None = None
        pmcid: str | None = None
        for aid in item.get("articleids") or []:
            if isinstance(aid, dict):
                idtype = str(aid.get("idtype") or "").lower()
                val = str(aid.get("value") or "").strip()
                if idtype == "doi" and val:
                    doi = val
                elif idtype == "pmc" and val:
                    pmcid = val

        nct_match = NCT_INLINE_RE.search(title)
        pubdate = str(item.get("epubdate") or item.get("pubdate") or "")
        return AssertionRecord(
            record_id=f"pubmed:{pmid}",
            source=self.source_id,
            source_record_id=pmid,
            record_type="publication",
            title=title,
            source_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            taxa=[],
            attributes={
                "pmid": pmid,
                "pmcid": pmcid,
                "doi": doi,
                "journal": item.get("fulljournalname") or item.get("source"),
                "pub_date": pubdate,
                "public_date": pubdate,
                "publication_types": pubtypes,
                "is_retracted": is_retracted,
                "correction_notes": correction_notes,
                "linked_nct_id": nct_match.group(1).upper() if nct_match else None,
            },
            provenance=provenance,
        )

    def _fetch_summaries(self, pmids: list[str], ctx: CollectionContext) -> tuple[list[AssertionRecord], list[str]]:
        if not pmids:
            return [], []
        params = {"db": "pubmed", "id": ",".join(pmids), "retmode": "json"}
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/esummary.fcgi",
            label="pubmed-esummary",
            query=params,
            params=params,
        )
        result_map = payload.get("result") if isinstance(payload, dict) else {}
        records: list[AssertionRecord] = []
        if isinstance(result_map, dict):
            for pmid in pmids:
                entry = result_map.get(pmid)
                if isinstance(entry, dict):
                    rec = self._summary_to_record(pmid, entry, prov)
                    if rec is not None:
                        records.append(rec)
        return records, [prov.request_url]

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "pubmed identifier cannot be empty")
        if clean.lower().startswith("pmid:"):
            clean = clean.split(":", 1)[1].strip()
        if clean.isdigit():
            records, urls = self._fetch_summaries([clean], ctx)
            return ConnectorResult(records=records, request_urls=urls, complete=True)
        return self.collect_taxon(clean, limit, ctx)

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = name.strip()
        if not clean:
            raise ConnectorError("invalid_query", "pubmed search query cannot be empty")
        cap = max(1, min(limit, 50))
        params = {"db": "pubmed", "term": clean, "retmode": "json", "retmax": str(cap)}
        search_payload, search_prov = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/esearch.fcgi",
            label="pubmed-esearch",
            query=params,
            params=params,
        )
        es = search_payload.get("esearchresult") if isinstance(search_payload, dict) else {}
        pmids = [str(i) for i in ((es or {}).get("idlist") or [])][:limit]
        total_raw = (es or {}).get("count")
        total = int(total_raw) if str(total_raw or "").isdigit() else len(pmids)
        records, sum_urls = self._fetch_summaries(pmids, ctx)
        return ConnectorResult(
            records=records,
            request_urls=[search_prov.request_url, *sum_urls],
            complete=len(records) >= total,
        )
