"""AlphaFold DB lookup by UniProt accession using the post-June-2026 schema."""

from __future__ import annotations

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, TaxonAssertion


class AlphaFoldConnector(BaseConnector):
    source_id = "alphafold-db"
    api = "https://alphafold.ebi.ac.uk/api/prediction"

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        accession = identifier.strip().upper()
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/{accession}",
            label="prediction",
            query={"uniprot_accession": accession},
        )
        records = []
        if payload == {} or payload == []:
            return ConnectorResult(
                request_urls=[prov.request_url],
                message=f"AlphaFold DB returned no model for {accession}; this is a coverage result, not an error",
            )
        models = payload if isinstance(payload, list) else [payload]
        for item in models[:limit]:
            if not isinstance(item, dict) or not item.get("modelEntityId"):
                raise ConnectorError(
                    "invalid_response",
                    "AlphaFold DB model item lacks required modelEntityId; no record was fabricated",
                    request_urls=[prov.request_url],
                )
            entry_id = str(item["modelEntityId"])
            scientific_name = item.get("organismScientificName")
            taxon_id = item.get("taxId")
            taxa = (
                [
                    TaxonAssertion(
                        scientific_name=scientific_name,
                        source=self.source_id,
                        source_taxon_id=str(taxon_id) if taxon_id is not None else None,
                        ncbi_taxon_id=taxon_id,
                    )
                ]
                if scientific_name
                else []
            )
            records.append(
                AssertionRecord(
                    record_id=f"alphafold-db:{entry_id}",
                    source=self.source_id,
                    source_record_id=entry_id,
                    record_type="predicted_structure",
                    title=f"AlphaFold model {entry_id}",
                    source_url=f"https://alphafold.ebi.ac.uk/entry/{accession}",
                    taxa=taxa,
                    attributes={
                        key: item.get(key)
                        for key in (
                            "uniprotAccession",
                            "uniprotId",
                            "gene",
                            "modelCreatedDate",
                            "latestVersion",
                            "allVersions",
                            "globalMetricValue",
                            "fractionPlddtVeryLow",
                            "fractionPlddtLow",
                            "fractionPlddtConfident",
                            "fractionPlddtVeryHigh",
                            "pdbUrl",
                            "cifUrl",
                            "bcifUrl",
                            "plddtDocUrl",
                            "paeDocUrl",
                            "amAnnotationsUrl",
                            "isUniProtReviewed",
                            "isUniProtReferenceProteome",
                            "sequenceStart",
                            "sequenceEnd",
                            "sequenceChecksum",
                        )
                        if item.get(key) is not None
                    },
                    provenance=prov,
                )
            )
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            message="Predicted model metadata; inspect pLDDT/PAE and model version before interpretation",
        )
