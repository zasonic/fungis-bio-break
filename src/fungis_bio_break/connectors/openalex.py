"""OpenAlex scholarly graph connector; search hits are never biological assertions."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord


class OpenAlexConnector(BaseConnector):
    source_id = "openalex"
    api = "https://api.openalex.org/works"

    def _auth_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        email = os.getenv("OPENALEX_EMAIL")
        api_key = os.getenv("OPENALEX_API_KEY")
        if email:
            params["mailto"] = email
        if api_key:
            params["api_key"] = api_key
        return params

    def _normalize_work(self, item: dict[str, Any], prov: Any) -> AssertionRecord | None:
        raw_id = item.get("id")
        if not raw_id:
            return None
        short_id = str(raw_id).rstrip("/").rsplit("/", 1)[-1]
        authors = [
            {
                "name": a.get("author", {}).get("display_name"),
                "orcid": a.get("author", {}).get("orcid"),
            }
            for a in (item.get("authorships") or [])[:10]
            if isinstance(a, dict)
        ]
        primary_location = item.get("primary_location") or {}
        source_venue = (primary_location.get("source") or {}).get("display_name")
        return AssertionRecord(
            record_id=f"openalex:{short_id}",
            source=self.source_id,
            source_record_id=short_id,
            record_type="literature",
            title=item.get("display_name") or item.get("title"),
            source_url=str(raw_id),
            taxa=[],
            attributes={
                "doi": item.get("doi"),
                "ids": item.get("ids", {}),
                "publication_year": item.get("publication_year"),
                "publication_date": item.get("publication_date"),
                "type": item.get("type"),
                "cited_by_count": item.get("cited_by_count"),
                "venue": source_venue,
                "open_access": item.get("open_access"),
                "authors": authors,
            },
            provenance=prov,
        )

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        params: dict[str, Any] = {
            "search": name.strip(),
            "per-page": min(limit, 100),
            **self._auth_params(),
        }
        payload, prov = self._request_json(
            ctx,
            "GET",
            self.api,
            label="literature-search",
            query=params,
            params=params,
        )
        results = payload.get("results", []) if isinstance(payload, dict) else []
        records = [rec for item in results[:limit] if (rec := self._normalize_work(item, prov)) is not None]
        meta = payload.get("meta", {}) if isinstance(payload, dict) else {}
        total = meta.get("count")
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=(total is None or total <= len(records)),
            message=(
                f"OpenAlex reports {total} works; requested {limit}, per-request cap 100; "
                "a search hit does not establish a biological association"
            ),
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip()
        if raw.startswith("10."):
            work_key = f"https://doi.org/{raw}"
        else:
            work_key = raw
        params = self._auth_params()
        url = f"{self.api}/{quote(work_key, safe=':/')}"
        payload, prov = self._request_json(
            ctx,
            "GET",
            url,
            label="work-lookup",
            query={"identifier": raw, **params},
            params=params or None,
        )
        rec = self._normalize_work(payload, prov) if isinstance(payload, dict) else None
        return ConnectorResult(
            records=[rec] if rec else [],
            request_urls=[prov.request_url],
            message="OpenAlex work metadata; bibliographic lookup does not establish organism associations",
        )
