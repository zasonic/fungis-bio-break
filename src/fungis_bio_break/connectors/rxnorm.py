"""NLM RxNorm REST (RxNav) connector for deterministic drug RxCUI resolution."""

from __future__ import annotations

from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord

BASE_URL = "https://rxnav.nlm.nih.gov/REST"


class RxNormConnector(BaseConnector):
    source_id = "rxnorm"

    def _fetch_rxcui_record(self, rxcui: str, ctx: CollectionContext) -> tuple[AssertionRecord | None, list[str]]:
        urls: list[str] = []
        props_payload, props_prov = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/rxcui/{rxcui}/properties.json",
            label=f"rxcui-{rxcui}-props",
            query={"rxcui": rxcui},
        )
        urls.append(props_prov.request_url)
        props = props_payload.get("properties") if isinstance(props_payload, dict) else None
        if not isinstance(props, dict) or not props.get("rxcui"):
            return None, urls

        all_payload, all_prov = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/rxcui/{rxcui}/allProperties.json",
            label=f"rxcui-{rxcui}-allprops",
            query={"rxcui": rxcui, "prop": "all"},
            params={"prop": "all"},
        )
        urls.append(all_prov.request_url)
        concepts = (
            ((all_payload.get("propConceptGroup") or {}).get("propConcept")) if isinstance(all_payload, dict) else []
        )
        codes: dict[str, list[str]] = {}
        names: list[str] = []
        for entry in concepts or []:
            if not isinstance(entry, dict):
                continue
            cat = str(entry.get("propCategory") or "")
            pname = str(entry.get("propName") or "")
            pval = str(entry.get("propValue") or "").strip()
            if not pval:
                continue
            if cat == "NAMES" and pval not in names:
                names.append(pval)
            elif cat == "CODES":
                codes.setdefault(pname, [])
                if pval not in codes[pname]:
                    codes[pname].append(pval)

        rx_id = str(props["rxcui"])
        canon_name = str(props.get("name") or rx_id)
        return (
            AssertionRecord(
                record_id=f"rxnorm:{rx_id}",
                source=self.source_id,
                source_record_id=rx_id,
                record_type="drug_concept",
                title=f"{canon_name} (RxCUI {rx_id})",
                source_url=f"https://mor.nlm.nih.gov/RxNav/search?searchBy=RXCUI&searchTerm={rx_id}",
                taxa=[],
                attributes={
                    "rxcui": rx_id,
                    "name": canon_name,
                    "tty": props.get("tty"),
                    "synonym": props.get("synonym"),
                    "umlscui": props.get("umlscui"),
                    "names": names,
                    "codes": codes,
                },
                provenance=props_prov,
            ),
            urls,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "rxnorm identifier cannot be empty")

        if clean.lower().startswith("rxcui:"):
            clean = clean.split(":", 1)[1].strip()

        if clean.isdigit():
            rec, urls = self._fetch_rxcui_record(clean, ctx)
            return ConnectorResult(records=[rec] if rec else [], request_urls=urls, complete=True)

        params: dict[str, Any] = {"name": clean, "search": "2"}
        id_payload, id_prov = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/rxcui.json",
            label="resolve-rxcui",
            query=params,
            params=params,
        )
        urls = [id_prov.request_url]
        rxcuis = ((id_payload.get("idGroup") or {}).get("rxnormId")) if isinstance(id_payload, dict) else []
        records: list[AssertionRecord] = []
        for rx_id in (rxcuis or [])[: max(1, min(limit, 10))]:
            rec, sub_urls = self._fetch_rxcui_record(str(rx_id), ctx)
            urls.extend(sub_urls)
            if rec is not None:
                records.append(rec)
        return ConnectorResult(records=records, request_urls=urls, complete=True)
