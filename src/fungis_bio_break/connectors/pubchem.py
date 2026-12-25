"""PubChem compound lookup without inferring fungal origin."""

from __future__ import annotations

from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord


class PubChemConnector(BaseConnector):
    source_id = "pubchem"
    api = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name"

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        properties = "Title,MolecularFormula,MolecularWeight,InChIKey,XLogP,TPSA"
        url = f"{self.api}/{quote(identifier, safe='')}/property/{properties}/JSON"
        query = {"compound_name_or_identifier": identifier, "properties": properties.split(",")}
        payload, prov = self._request_json(ctx, "GET", url, label="compound-properties", query=query)
        records = []
        properties_found = payload.get("PropertyTable", {}).get("Properties", [])
        for item in properties_found[:limit]:
            cid = str(item["CID"])
            records.append(
                AssertionRecord(
                    record_id=f"pubchem:{cid}",
                    source=self.source_id,
                    source_record_id=cid,
                    record_type="compound",
                    title=item.get("Title"),
                    source_url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
                    taxa=[],
                    attributes={k: v for k, v in item.items() if k != "CID"},
                    provenance=prov,
                )
            )
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            message=(
                f"Compound identity only; {len(records)} of {len(properties_found)} returned CIDs were normalized; "
                "no fungal origin or bioactivity is inferred"
            ),
        )
