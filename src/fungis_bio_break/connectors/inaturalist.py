"""iNaturalist v1 observations connector with per-record and per-photo rights preservation.

Observation quality grade (`research`, `needs_id`, `casual`), coordinate obscuration/geoprivacy,
observation-level `license_code`, and photo-level `license_code` values are preserved separately.
"""

from __future__ import annotations

from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance, TaxonAssertion


class INaturalistConnector(BaseConnector):
    source_id = "inaturalist"
    api = "https://api.inaturalist.org/v1/observations"
    page_cap = 100

    def _normalize_observation(self, item: dict[str, Any], prov: Provenance) -> AssertionRecord:
        obs_id = item.get("id")
        if obs_id is None:
            raise ConnectorError(
                "invalid_response",
                "iNaturalist observation lacks required 'id'; no record was fabricated",
                request_urls=[prov.request_url],
            )
        obs_str = str(obs_id)
        taxon = item.get("taxon") if isinstance(item.get("taxon"), dict) else {}
        taxon_name = taxon.get("name") or item.get("species_guess")
        taxon_id = taxon.get("id")
        taxa = (
            [
                TaxonAssertion(
                    scientific_name=str(taxon_name),
                    source=self.source_id,
                    source_taxon_id=str(taxon_id) if taxon_id is not None else None,
                    rank=str(taxon["rank"]) if taxon.get("rank") else None,
                )
            ]
            if taxon_name
            else []
        )

        raw_photos = item.get("photos") if isinstance(item.get("photos"), list) else []
        commercial_only = bool(getattr(self, "_active_commercial_only", False))
        allowed_codes = {"cc0", "cc-by", "cc-by-sa"}
        photos = [
            {
                "id": photo.get("id"),
                "license_code": photo.get("license_code"),
                "attribution": photo.get("attribution"),
                "url": photo.get("url"),
            }
            for photo in raw_photos
            if isinstance(photo, dict)
            and (not commercial_only or str(photo.get("license_code") or "").strip().lower() in allowed_codes)
        ]
        user = item.get("user") if isinstance(item.get("user"), dict) else {}
        quality = item.get("quality_grade")
        title = f"iNaturalist observation {obs_str}"
        if taxon_name:
            title = f"{taxon_name} ({quality or 'ungraded'}, obs {obs_str})"

        return AssertionRecord(
            record_id=f"inaturalist:{obs_str}",
            source=self.source_id,
            source_record_id=obs_str,
            record_type="occurrence",
            title=title,
            source_url=item.get("uri") or f"https://www.inaturalist.org/observations/{obs_str}",
            taxa=taxa,
            attributes={
                "observation_id": obs_id,
                "quality_grade": quality,
                "license_code": item.get("license_code"),
                "observed_on": item.get("observed_on"),
                "time_observed_at": item.get("time_observed_at"),
                "place_guess": item.get("place_guess"),
                "location": item.get("location"),
                "positional_accuracy": item.get("positional_accuracy"),
                "obscured": item.get("obscured"),
                "geoprivacy": item.get("geoprivacy"),
                "taxon_geoprivacy": item.get("taxon_geoprivacy"),
                "captive": item.get("captive"),
                "identifications_count": item.get("identifications_count"),
                "num_identification_agreements": item.get("num_identification_agreements"),
                "num_identification_disagreements": item.get("num_identification_disagreements"),
                "observer_login": user.get("login"),
                "photo_count": len(photos),
                "photos": photos,
            },
            provenance=prov,
        )

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        cleaned = name.strip()
        if not cleaned:
            raise ConnectorError("invalid_query", "iNaturalist taxon name cannot be blank")

        commercial_only = bool(ctx.options.get("commercial_safe"))
        page_limit = min(limit, self.page_cap)
        params: dict[str, Any] = {
            "taxon_name": cleaned,
            "per_page": page_limit,
            "order_by": "id",
            "order": "desc",
        }
        if commercial_only:
            params["license"] = "cc0,cc-by,cc-by-sa"
            params["photo_license"] = "cc0,cc-by,cc-by-sa"
        quality_grade = ctx.options.get("inat_quality_grade")
        if quality_grade:
            params["quality_grade"] = str(quality_grade)

        payload, prov = self._request_json(
            ctx,
            "GET",
            self.api,
            label="observations",
            query=params,
            params=params,
        )
        raw_results = payload.get("results") or [] if isinstance(payload, dict) else []
        total = payload.get("total_results") if isinstance(payload, dict) else None
        allowed_codes = {"cc0", "cc-by", "cc-by-sa"}
        self._active_commercial_only = commercial_only
        try:
            records = [
                self._normalize_observation(item, prov)
                for item in raw_results[:page_limit]
                if isinstance(item, dict)
                and (not commercial_only or str(item.get("license_code") or "").strip().lower() in allowed_codes)
            ]
        finally:
            self._active_commercial_only = False
        total_int = int(total) if isinstance(total, int) else len(raw_results)
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=(total_int <= len(records)) and (limit <= self.page_cap),
            message=(
                f"iNaturalist returned {len(records)} of {total_int} observation(s); "
                "research grade is not equivalent to specimen voucher determination, "
                "and observation vs photo license_code values apply independently (null means all rights reserved)"
            ),
        )
