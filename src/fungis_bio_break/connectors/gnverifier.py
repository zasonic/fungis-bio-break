"""Global Names Verifier candidate resolution across biodiversity checklists.

Matches are returned as source-attributed candidates only; bestResult and match scores
are never promoted into taxonomic equivalence.
"""

from __future__ import annotations

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord, TaxonAssertion


class GlobalNamesVerifierConnector(BaseConnector):
    source_id = "global-names-verifier"
    api = "https://verifier.globalnames.org/api/v1/verifications"

    def resolve(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        body = {
            "nameStrings": [name],
            "withAllMatches": True,
            "withCapitalRule": False,
        }
        payload, prov = self._request_json(
            ctx,
            "POST",
            self.api,
            label="name-verification",
            query=body,
            json_body=body,
        )
        records: list[AssertionRecord] = []
        total_candidates = 0
        for name_entry in payload.get("names", []) or []:
            matches = name_entry.get("results") or []
            if not matches and name_entry.get("bestResult"):
                matches = [name_entry["bestResult"]]
            total_candidates += len(matches)
            for item in matches:
                if len(records) >= limit:
                    break
                ds_id = item.get("dataSourceId", "unknown")
                ds_title = item.get("dataSourceTitleShort") or f"source-{ds_id}"
                native_id = str(item.get("recordId") or item.get("matchedName") or len(records))
                matched_name = item.get("matchedName") or item.get("matchedCanonicalSimple") or name
                score = item.get("sortScore")
                confidence = float(score) if isinstance(score, (int, float)) else None
                records.append(
                    AssertionRecord(
                        record_id=f"global-names-verifier:{ds_id}:{native_id}",
                        source=self.source_id,
                        source_record_id=f"{ds_id}:{native_id}",
                        record_type="taxon_verification",
                        title=f"{matched_name} ({ds_title})",
                        source_url=item.get("outlink") or "https://verifier.globalnames.org/",
                        taxa=[
                            TaxonAssertion(
                                scientific_name=matched_name,
                                source=f"global-names-verifier:{ds_title}",
                                source_taxon_id=native_id,
                                status=item.get("taxonomicStatus"),
                                match_type=item.get("matchType"),
                                confidence=confidence,
                            )
                        ],
                        attributes={
                            "inputName": name_entry.get("name", name),
                            "overallMatchType": name_entry.get("matchType"),
                            "dataSourceId": ds_id,
                            "dataSourceTitleShort": ds_title,
                            "recordId": item.get("recordId"),
                            "matchedName": matched_name,
                            "matchedCanonicalSimple": item.get("matchedCanonicalSimple"),
                            "currentName": item.get("currentName"),
                            "currentRecordId": item.get("currentRecordId"),
                            "taxonomicStatus": item.get("taxonomicStatus"),
                            "classificationPath": item.get("classificationPath"),
                            "classificationRanks": item.get("classificationRanks"),
                            "entryDate": item.get("entryDate"),
                            "isSynonym": item.get("isSynonym"),
                        },
                        provenance=prov,
                    )
                )
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=total_candidates <= limit,
            message=(
                f"Global Names Verifier returned {len(records)} of {total_candidates} candidate matches; "
                "bestResult and scores never establish taxonomic equivalence"
            ),
        )
