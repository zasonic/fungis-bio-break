"""openFDA Drugs@FDA, SPL Label, and Manufacturing Enforcement connector."""

from __future__ import annotations

from typing import Any

import httpx

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult, sanitize_url
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

BASE_URL = "https://api.fda.gov/drug"


class OpenFDAConnector(BaseConnector):
    source_id = "openfda"

    def _safe_fda_get(
        self,
        ctx: CollectionContext,
        endpoint: str,
        search_expr: str,
        limit: int,
        label: str,
    ) -> tuple[list[dict[str, Any]], Provenance | None, str]:
        """Query openFDA while treating HTTP 404 NOT_FOUND as an empty result set."""

        url = f"{BASE_URL}/{endpoint}.json"
        params = {"search": search_expr, "limit": str(max(1, min(limit, 50)))}
        query = {"endpoint": endpoint, **params}
        try:
            response = ctx.client.get(url, params=params, headers={"Accept": "application/json"})
        except httpx.TransportError as exc:
            raise ConnectorError(
                "request_failed",
                f"openfda {type(exc).__name__}; no regulatory absence is implied",
            ) from exc

        req_url = sanitize_url(str(response.request.url))
        if response.status_code == 404:
            payload, provenance = ctx.capture_json(response, label=f"{label}-empty", query=query)
            return [], provenance, req_url
        if response.status_code >= 400:
            raise ConnectorError(
                "http_error",
                f"openfda returned HTTP {response.status_code} on {endpoint}",
                request_urls=[req_url],
            )
        payload, provenance = ctx.capture_json(response, label=label, query=query)
        results = payload.get("results") if isinstance(payload, dict) else []
        return [r for r in (results or []) if isinstance(r, dict)], provenance, req_url

    def _parse_drugsfda(self, item: dict[str, Any], provenance: Provenance) -> AssertionRecord:
        app_num = str(item.get("application_number") or "UNKNOWN")
        sponsor = str(item.get("sponsor_name") or "")
        products = item.get("products") or []
        brands = sorted({str(p.get("brand_name")) for p in products if isinstance(p, dict) and p.get("brand_name")})
        submissions = item.get("submissions") or []
        orig_dates = sorted(
            str(s.get("submission_status_date"))
            for s in submissions
            if isinstance(s, dict) and s.get("submission_status_date")
        )
        raw_date = orig_dates[0] if orig_dates else None
        iso_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}" if raw_date and len(raw_date) == 8 else raw_date

        title_brand = ", ".join(brands) if brands else app_num
        return AssertionRecord(
            record_id=f"openfda:drugsfda:{app_num}",
            source=self.source_id,
            source_record_id=app_num,
            record_type="fda_approval",
            title=f"{title_brand} ({app_num})",
            source_url="https://www.accessdata.fda.gov/scripts/cder/daf/",
            taxa=[],
            attributes={
                "application_number": app_num,
                "sponsor_name": sponsor,
                "brand_names": brands,
                "submission_status": "AP",
                "submission_status_date": iso_date,
                "public_date": iso_date,
                "products_count": len(products),
                "submissions_count": len(submissions),
            },
            provenance=provenance,
        )

    def _parse_label(self, item: dict[str, Any], provenance: Provenance) -> AssertionRecord:
        openfda_meta = item.get("openfda") or {}
        set_id = str(item.get("set_id") or item.get("id") or "unknown")
        brands = openfda_meta.get("brand_name") or []
        generics = openfda_meta.get("generic_name") or []
        app_nums = openfda_meta.get("application_number") or []
        eff_time = str(item.get("effective_time") or "")
        iso_date = f"{eff_time[:4]}-{eff_time[4:6]}-{eff_time[6:8]}" if len(eff_time) == 8 else None
        title = f"{brands[0] if brands else (generics[0] if generics else set_id)} SPL Label"
        return AssertionRecord(
            record_id=f"openfda:label:{set_id}",
            source=self.source_id,
            source_record_id=set_id,
            record_type="fda_spl_label",
            title=title,
            source_url=f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={set_id}",
            taxa=[],
            attributes={
                "set_id": set_id,
                "application_number": app_nums[0] if app_nums else None,
                "brand_names": brands,
                "generic_names": generics,
                "rxcui": openfda_meta.get("rxcui") or [],
                "unii": openfda_meta.get("unii") or [],
                "public_date": iso_date,
                "indications_and_usage": ((item.get("indications_and_usage") or [""])[0])[:1500],
                "boxed_warning": ((item.get("boxed_warning") or [""])[0])[:1000] if item.get("boxed_warning") else None,
            },
            provenance=provenance,
        )

    def _parse_enforcement(self, item: dict[str, Any], provenance: Provenance) -> AssertionRecord:
        recall_num = str(item.get("recall_number") or item.get("event_id") or "unknown")
        raw_date = str(item.get("report_date") or item.get("recall_initiation_date") or "")
        iso_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}" if len(raw_date) == 8 else None
        return AssertionRecord(
            record_id=f"openfda:enforcement:{recall_num}",
            source=self.source_id,
            source_record_id=recall_num,
            record_type="fda_enforcement",
            title=f"FDA Enforcement {recall_num}: {str(item.get('product_description') or '')[:100]}",
            source_url="https://open.fda.gov/apis/drug/enforcement/",
            taxa=[],
            attributes={
                "recall_number": recall_num,
                "classification": item.get("classification"),
                "status": item.get("status"),
                "recalling_firm": item.get("recalling_firm"),
                "reason_for_recall": item.get("reason_for_recall"),
                "public_date": iso_date,
            },
            provenance=provenance,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "openfda identifier cannot be empty")

        records: list[AssertionRecord] = []
        urls: list[str] = []
        cap = max(1, min(limit, 25))

        if clean.lower().startswith("enforcement:"):
            term = clean.split(":", 1)[1].strip()
            items, prov, u = self._safe_fda_get(ctx, "enforcement", f'"{term}"', cap, "enforcement")
            urls.append(u)
            if prov:
                records.extend(self._parse_enforcement(i, prov) for i in items)
            return ConnectorResult(records=records[:limit], request_urls=urls, complete=True)

        if clean.lower().startswith("app:"):
            app = clean.split(":", 1)[1].strip().upper()
            items, prov, u = self._safe_fda_get(ctx, "drugsfda", f'application_number:"{app}"', cap, "drugsfda-app")
            urls.append(u)
            if prov:
                records.extend(self._parse_drugsfda(i, prov) for i in items)
            return ConnectorResult(records=records[:limit], request_urls=urls, complete=True)

        quoted = clean.replace('"', "")
        df_expr = (
            f'openfda.generic_name:"{quoted}" OR openfda.brand_name:"{quoted}"'
            f' OR products.brand_name:"{quoted}" OR products.active_ingredients.name:"{quoted}"'
        )
        df_items, df_prov, u1 = self._safe_fda_get(ctx, "drugsfda", df_expr, cap, "drugsfda")
        urls.append(u1)
        if df_prov:
            records.extend(self._parse_drugsfda(i, df_prov) for i in df_items)

        lbl_expr = (
            f'openfda.generic_name:"{quoted}" OR openfda.brand_name:"{quoted}"'
            f' OR openfda.substance_name:"{quoted}"'
        )
        lbl_items, lbl_prov, u2 = self._safe_fda_get(ctx, "label", lbl_expr, min(cap, 5), "label")
        urls.append(u2)
        if lbl_prov:
            records.extend(self._parse_label(i, lbl_prov) for i in lbl_items)

        enf_items, enf_prov, u3 = self._safe_fda_get(ctx, "enforcement", f'"{quoted}"', min(cap, 5), "enforcement")
        urls.append(u3)
        if enf_prov:
            records.extend(self._parse_enforcement(i, enf_prov) for i in enf_items)

        return ConnectorResult(records=records[:limit], request_urls=urls, complete=True)
