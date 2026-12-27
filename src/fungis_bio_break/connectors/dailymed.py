"""DailyMed Structured Product Labeling (SPL v2) connector."""

from __future__ import annotations

import re
from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
BASE_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2"


class DailyMedConnector(BaseConnector):
    source_id = "dailymed"

    def _item_to_record(self, item: dict[str, Any], provenance: Provenance) -> AssertionRecord | None:
        setid = str(item.get("setid") or "").strip()
        if not setid:
            return None
        title = str(item.get("title") or setid)
        pub_date = item.get("published_date")
        return AssertionRecord(
            record_id=f"dailymed:{setid}",
            source=self.source_id,
            source_record_id=setid,
            record_type="fda_spl_label",
            title=title,
            source_url=f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={setid}",
            taxa=[],
            attributes={
                "setid": setid,
                "spl_version": item.get("spl_version"),
                "published_date": pub_date,
                "public_date": pub_date,
            },
            provenance=provenance,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "dailymed identifier cannot be empty")

        if UUID_RE.fullmatch(clean):
            payload, provenance = self._request_json(
                ctx,
                "GET",
                f"{BASE_URL}/spls/{clean.lower()}.json",
                label=f"spl-{clean.lower()}",
                query={"setid": clean.lower()},
            )
            data = payload.get("data") if isinstance(payload, dict) else None
            rec = self._item_to_record(data, provenance) if isinstance(data, dict) else None
            return ConnectorResult(records=[rec] if rec else [], request_urls=[provenance.request_url])

        params = {"drug_name": clean, "pagesize": str(max(1, min(limit, 100)))}
        payload, provenance = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/spls.json",
            label="search-spls",
            query=params,
            params=params,
        )
        items = payload.get("data") if isinstance(payload, dict) else []
        records: list[AssertionRecord] = []
        for item in (items or [])[:limit]:
            if isinstance(item, dict):
                rec = self._item_to_record(item, provenance)
                if rec is not None:
                    records.append(rec)
        return ConnectorResult(records=records, request_urls=[provenance.request_url], complete=True)
