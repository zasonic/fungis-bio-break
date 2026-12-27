"""Global Biotic Interactions (GloBI) connector for ecological and host-pathogen statements.

Interaction records preserve the upstream study citation, interaction predicate, source taxon,
and partner (target) taxon separately rather than asserting symmetric consensus interactions.
"""

from __future__ import annotations

import hashlib
from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance, TaxonAssertion


class GloBIConnector(BaseConnector):
    source_id = "globi"
    api = "https://api.globalbioticinteractions.org/interaction"
    page_cap = 100

    def _normalize_interaction(self, item: dict[str, Any], index: int, prov: Provenance) -> AssertionRecord:
        source_obj = item.get("source") if isinstance(item.get("source"), dict) else {}
        target_obj = item.get("target") if isinstance(item.get("target"), dict) else {}

        source_name = item.get("source_taxon_name") or source_obj.get("name")
        source_ext_id = item.get("source_taxon_external_id") or source_obj.get("id")
        target_name = item.get("target_taxon_name") or target_obj.get("name")
        target_ext_id = item.get("target_taxon_external_id") or target_obj.get("id")
        interaction_type = item.get("interaction_type") or item.get("type") or "interactsWith"
        study_title = item.get("study_title")
        study_ref = item.get("study") or item.get("study_url")

        key_material = "|".join(
            str(part or "")
            for part in (
                source_ext_id or source_name,
                interaction_type,
                target_ext_id or target_name,
                study_ref or study_title,
                item.get("latitude"),
                item.get("longitude"),
                index,
            )
        )
        digest = hashlib.sha256(key_material.encode("utf-8")).hexdigest()[:12]

        taxa: list[TaxonAssertion] = []
        if source_name:
            taxa.append(
                TaxonAssertion(
                    scientific_name=str(source_name),
                    source=self.source_id,
                    source_taxon_id=str(source_ext_id) if source_ext_id else None,
                )
            )

        title_parts = [str(source_name or "Unknown source"), str(interaction_type), str(target_name or "Unknown")]
        return AssertionRecord(
            record_id=f"globi:{digest}",
            source=self.source_id,
            source_record_id=digest,
            record_type="interaction",
            title=" ".join(title_parts),
            source_url=str(study_ref) if isinstance(study_ref, str) and study_ref.startswith("http") else (
                "https://www.globalbioticinteractions.org/"
            ),
            taxa=taxa,
            attributes={
                "interaction_type": interaction_type,
                "source_taxon_name": source_name,
                "source_taxon_external_id": source_ext_id,
                "source_taxon_path": item.get("source_taxon_path") or source_obj.get("path"),
                "target_taxon_name": target_name,
                "target_taxon_external_id": target_ext_id,
                "target_taxon_path": item.get("target_taxon_path") or target_obj.get("path"),
                "study": study_ref if study_ref != "null" else None,
                "study_title": study_title if study_title != "null" else None,
                "study_doi": item.get("study_doi"),
                "latitude": item.get("latitude"),
                "longitude": item.get("longitude"),
                "locality_name": item.get("locality_name"),
                "source_specimen_life_stage": item.get("source_specimen_life_stage"),
                "target_specimen_life_stage": item.get("target_specimen_life_stage"),
            },
            provenance=prov,
        )

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        cleaned = name.strip()
        if not cleaned:
            raise ConnectorError("invalid_query", "GloBI taxon name cannot be blank")

        page_limit = min(limit, self.page_cap)
        params: dict[str, Any] = {
            "sourceTaxon": cleaned,
            "includeObservations": "true",
            "type": "json.v2",
            "limit": page_limit,
        }
        interaction_filter = ctx.options.get("globi_interaction_type")
        if interaction_filter:
            params["interactionType"] = str(interaction_filter)

        payload, prov = self._request_json(
            ctx,
            "GET",
            self.api,
            label="interactions",
            query=params,
            params=params,
        )
        if not isinstance(payload, list):
            raise ConnectorError(
                "invalid_response",
                "GloBI json.v2 endpoint did not return a JSON list; raw response was retained",
                request_urls=[prov.request_url],
            )

        items = [item for item in payload if isinstance(item, dict)]
        records = [self._normalize_interaction(item, idx, prov) for idx, item in enumerate(items[:page_limit])]
        # GloBI json.v2 streams up to `limit` rows without a total count header; hitting the cap may truncate.
        complete = (len(items) < page_limit) and (limit <= self.page_cap)
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=complete,
            message=(
                f"GloBI returned {len(records)} source-attributed interaction observation(s); "
                "inspect study provenance and contributing dataset licenses before ecological synthesis"
            ),
        )
