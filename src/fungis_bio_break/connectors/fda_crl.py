"""openFDA Transparency Complete Response Letters (CRL) connector.

Queries the official zero-auth FDA Transparency CRL archive (`api.fda.gov/transparency/crl.json`),
retains immutable raw JSON snapshots, parses application numbers and letter dates into ISO-8601,
and runs deterministic eCTD Module 3/4/5 deficiency categorization without proprietary LLMs.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult, sanitize_url
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

BASE_URL = "https://api.fda.gov/transparency/crl.json"
APP_NUM_RE = re.compile(r"^(NDA|BLA|ANDA)\s*(\d{4,7})$", re.IGNORECASE)
MMDDYYYY_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")

CRL_DEFICIENCY_RULES: tuple[tuple[str, int, tuple[str, ...]], ...] = (
    (
        "CMC_MANUFACTURING",
        3,
        (
            "facility",
            "inspection",
            "cgmp",
            "manufacturing",
            "sterility",
            "stability",
            "impurity",
            "chemistry, manufacturing",
        ),
    ),
    (
        "CLINICAL_EFFICACY",
        5,
        (
            "efficacy",
            "primary endpoint",
            "non-inferiority",
            "noninferiority",
            "clinical benefit",
            "substantial evidence",
        ),
    ),
    (
        "CLINICAL_SAFETY",
        5,
        (
            "safety",
            "adverse",
            "toxicity",
            "hepatotoxicity",
            "mortality",
            "rems",
        ),
    ),
    (
        "BIOSTATISTICS_DESIGN",
        5,
        (
            "statistical",
            "multiplicity",
            "missing data",
            "sensitivity analysis",
            "study design",
        ),
    ),
    (
        "NONCLINICAL_TOXICOLOGY",
        4,
        (
            "nonclinical",
            "carcinogenicity",
            "toxicology",
            "reproductive",
        ),
    ),
)


def _normalize_letter_date(raw_date: Any) -> str | None:
    if not raw_date:
        return None
    text = str(raw_date).strip()
    m = MMDDYYYY_RE.match(text)
    if m:
        return f"{m.group(3)}-{m.group(1)}-{m.group(2)}"
    return text or None


def classify_crl_deficiencies(text: str) -> list[dict[str, Any]]:
    """Deterministically tag eCTD module deficiency categories cited in FDA CRL text."""

    low = text.lower()
    if not low.strip():
        return []
    findings: list[dict[str, Any]] = []
    for category, ectd_module, keywords in CRL_DEFICIENCY_RULES:
        matched = [kw for kw in keywords if kw in low]
        if matched:
            findings.append(
                {
                    "category": category,
                    "ectd_module": ectd_module,
                    "matched_terms": matched,
                }
            )
    return findings


class FDACRLArchiveConnector(BaseConnector):
    source_id = "fda-crl-archive"

    def _safe_crl_get(
        self,
        ctx: CollectionContext,
        search_expr: str,
        limit: int,
        label: str,
    ) -> tuple[list[dict[str, Any]], Provenance | None, str]:
        params = {"search": search_expr, "limit": str(max(1, min(limit, 50)))}
        query = {"endpoint": "transparency/crl", **params}
        try:
            response = ctx.client.get(BASE_URL, params=params, headers={"Accept": "application/json"})
        except httpx.TransportError as exc:
            raise ConnectorError(
                "request_failed",
                f"fda-crl-archive {type(exc).__name__}; no regulatory absence is implied",
            ) from exc

        req_url = sanitize_url(str(response.request.url))
        if response.status_code == 404:
            _, provenance = ctx.capture_json(response, label=f"{label}-empty", query=query)
            return [], provenance, req_url
        if response.status_code >= 400:
            raise ConnectorError(
                "http_error",
                f"fda-crl-archive returned HTTP {response.status_code}",
                request_urls=[req_url],
            )
        payload, provenance = ctx.capture_json(response, label=label, query=query)
        results = payload.get("results") if isinstance(payload, dict) else []
        return [r for r in (results or []) if isinstance(r, dict)], provenance, req_url

    def _item_to_record(self, item: dict[str, Any], provenance: Provenance) -> AssertionRecord:
        raw_apps = item.get("application_number") or []
        app_list = [str(a).strip() for a in raw_apps if a] if isinstance(raw_apps, list) else [str(raw_apps).strip()]
        primary_app = app_list[0] if app_list else "UNKNOWN"
        compact_app = re.sub(r"\s+", "", primary_app).upper()
        iso_date = _normalize_letter_date(item.get("letter_date"))
        file_name = str(item.get("file_name") or "").strip()
        rec_key = file_name.replace(".pdf", "") if file_name else f"{compact_app}-{iso_date or 'undated'}"
        full_text = str(item.get("text") or "")
        deficiencies = classify_crl_deficiencies(full_text)
        company = str(item.get("company_name") or "").strip()
        letter_type = str(item.get("letter_type") or "COMPLETE RESPONSE").strip()
        centers = item.get("approver_center") if isinstance(item.get("approver_center"), list) else []

        return AssertionRecord(
            record_id=f"fda-crl-archive:{rec_key}",
            source=self.source_id,
            source_record_id=rec_key,
            record_type="fda_crl",
            title=f"FDA {letter_type}: {primary_app}" + (f" ({company})" if company else ""),
            source_url="https://open.fda.gov/apis/transparency/crl/",
            taxa=[],
            attributes={
                "application_number": compact_app,
                "application_numbers": app_list,
                "letter_type": letter_type,
                "letter_date": iso_date,
                "letter_year": item.get("letter_year"),
                "public_date": iso_date,
                "approval_status": item.get("approval_status"),
                "approver_name": item.get("approver_name"),
                "approver_title": item.get("approver_title"),
                "approver_center": centers,
                "sponsor_name": company or None,
                "file_name": file_name or None,
                "deficiencies": deficiencies,
                "text_excerpt": full_text[:4000],
            },
            provenance=provenance,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "fda-crl-archive identifier cannot be empty")
        cap = max(1, min(limit, 50))

        raw_app_q = clean[4:].strip() if clean.lower().startswith("app:") else clean
        app_match = APP_NUM_RE.match(raw_app_q)
        if app_match:
            prefix = app_match.group(1).upper()
            digits = app_match.group(2)
            expr = f'application_number:"{prefix} {digits}" OR application_number:"{prefix}{digits}"'
            label = f"crl-app-{prefix}{digits}"
        elif clean.lower().startswith("company:"):
            comp = clean.split(":", 1)[1].strip().replace('"', "")
            expr = f'company_name:"{comp}"'
            label = "crl-company"
        else:
            quoted = clean.replace('"', "")
            expr = f'text:"{quoted}" OR company_name:"{quoted}"'
            label = "crl-search"

        items, prov, req_url = self._safe_crl_get(ctx, expr, cap, label)
        records = [self._item_to_record(item, prov) for item in items] if prov else []
        return ConnectorResult(records=records[:limit], request_urls=[req_url], complete=True)
