"""NCBI Taxonomy lookup through official E-utilities."""

from __future__ import annotations

import os

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.models import AssertionRecord, TaxonAssertion


class NCBITaxonomyConnector(BaseConnector):
    source_id = "ncbi-taxonomy"
    api = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

    @staticmethod
    def _credentials() -> dict[str, str]:
        params = {"tool": "fungis_bio_break"}
        if email := os.getenv("NCBI_EMAIL"):
            params["email"] = email
        if api_key := os.getenv("NCBI_API_KEY"):
            params["api_key"] = api_key
        return params

    def resolve(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        search_params = {
            "db": "taxonomy",
            "term": f'"{name}"[Scientific Name]',
            "retmode": "json",
            "retmax": min(limit, 100),
            **self._credentials(),
        }
        search, search_prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/esearch.fcgi",
            label="taxonomy-esearch",
            query=search_params,
            params=search_params,
        )
        ids = search.get("esearchresult", {}).get("idlist", [])
        request_urls = [search_prov.request_url]
        if not ids:
            return ConnectorResult(
                request_urls=request_urls,
                message="NCBI Taxonomy returned no exact scientific-name match",
            )
        summary_params = {
            "db": "taxonomy",
            "id": ",".join(ids),
            "retmode": "json",
            **self._credentials(),
        }
        summary, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/esummary.fcgi",
            label="taxonomy-esummary",
            query=summary_params,
            params=summary_params,
        )
        request_urls.append(prov.request_url)
        result = summary.get("result", {})
        records = []
        for uid in result.get("uids", []):
            item = result[uid]
            scientific_name = item.get("scientificname", "unknown")
            records.append(
                AssertionRecord(
                    record_id=f"ncbi-taxonomy:{uid}",
                    source=self.source_id,
                    source_record_id=str(uid),
                    record_type="taxon",
                    title=scientific_name,
                    source_url=f"https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id={uid}",
                    taxa=[
                        TaxonAssertion(
                            scientific_name=scientific_name,
                            source=self.source_id,
                            source_taxon_id=str(uid),
                            rank=item.get("rank"),
                            ncbi_taxon_id=int(uid),
                        )
                    ],
                    attributes={
                        key: item.get(key)
                        for key in ("commonname", "genbankcommonname", "division", "geneticcode")
                        if item.get(key) is not None
                    },
                    provenance=prov,
                )
            )
        return ConnectorResult(
            records=records,
            request_urls=request_urls,
            message=f"NCBI Taxonomy normalized {len(records)} records; requested {limit}, per-request cap 100",
        )

    collect_taxon = resolve
