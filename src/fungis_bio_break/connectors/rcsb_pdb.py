"""RCSB PDB entry discovery by experimentally sourced organism."""

from __future__ import annotations

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord


class RCSBPDBConnector(BaseConnector):
    source_id = "rcsb-pdb"
    api = "https://search.rcsb.org/rcsbsearch/v2/query"

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        body = {
            "query": {
                "type": "terminal",
                "service": "text",
                "parameters": {
                    "attribute": "rcsb_entity_source_organism.scientific_name",
                    "operator": "exact_match",
                    "value": name,
                },
            },
            "return_type": "entry",
            "request_options": {
                "paginate": {"start": 0, "rows": min(limit, 100)},
                "results_content_type": ["experimental"],
            },
        }
        query = {"source_organism_scientific_name": name, "limit": min(limit, 100)}
        payload, prov = self._request_json(ctx, "POST", self.api, label="structure-search", query=query, json_body=body)
        records = []
        for item in payload.get("result_set", []):
            pdb_id = item["identifier"]
            records.append(
                AssertionRecord(
                    record_id=f"rcsb-pdb:{pdb_id}",
                    source=self.source_id,
                    source_record_id=pdb_id,
                    record_type="structure_entry",
                    title=f"PDB entry {pdb_id}",
                    source_url=f"https://www.rcsb.org/structure/{pdb_id}",
                    taxa=[],
                    attributes={
                        "score": item.get("score"),
                        "search_criterion": "rcsb_entity_source_organism.scientific_name",
                        "note": "Entry-level result; inspect entity metadata before assigning every chain to the taxon",
                    },
                    provenance=prov,
                )
            )
        total = payload.get("total_count")
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            message=(
                f"RCSB PDB reports {total} matching entries; this run retrieved {len(records)}; "
                f"requested {limit}, per-request cap 100"
            ),
        )
