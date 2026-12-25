"""UniProtKB protein search by source organism name."""

from __future__ import annotations

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord, TaxonAssertion


class UniProtConnector(BaseConnector):
    source_id = "uniprot"
    api = "https://rest.uniprot.org/uniprotkb/search"

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        escaped = name.replace("\\", "\\\\").replace('"', '\\"')
        params = {
            "query": f'(organism_name:"{escaped}")',
            "format": "json",
            "size": min(limit, 100),
        }
        payload, prov = self._request_json(ctx, "GET", self.api, label="protein-search", query=params, params=params)
        records = []
        for item in payload.get("results", []):
            accession = item["primaryAccession"]
            organism = item.get("organism", {})
            scientific_name = organism.get("scientificName", name)
            protein = item.get("proteinDescription", {})
            recommended = protein.get("recommendedName", {})
            full_name = recommended.get("fullName", {}).get("value")
            if not full_name and protein.get("submissionNames"):
                full_name = protein["submissionNames"][0].get("fullName", {}).get("value")
            taxon_id = organism.get("taxonId", organism.get("taxonIdentifier"))
            records.append(
                AssertionRecord(
                    record_id=f"uniprot:{accession}",
                    source=self.source_id,
                    source_record_id=accession,
                    record_type="protein",
                    title=full_name or item.get("uniProtkbId", accession),
                    source_url=f"https://www.uniprot.org/uniprotkb/{accession}/entry",
                    taxa=[
                        TaxonAssertion(
                            scientific_name=scientific_name,
                            source=self.source_id,
                            source_taxon_id=str(taxon_id) if taxon_id is not None else None,
                            ncbi_taxon_id=taxon_id,
                        )
                    ],
                    attributes={
                        "entryType": item.get("entryType"),
                        "proteinDescription": protein,
                        "genes": item.get("genes", []),
                        "sequence": item.get("sequence", {}),
                        "annotationScore": item.get("annotationScore"),
                        "proteinExistence": item.get("proteinExistence"),
                    },
                    provenance=prov,
                )
            )
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            message=f"UniProt normalized {len(records)} records; requested {limit}, per-request cap 100",
        )
