"""ChEBI 2.0 public REST API connector for chemical entity and ontology lookups.

Uses the ChEBI 2.0 REST backend (compound/<id>/ and es_search/). Chemical roles and
ontology relations are preserved as attributes and never converted into organism-production
assertions (`taxa=[]`).
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

CHEBI_ID_RE = re.compile(r"^(?:CHEBI:)?(\d+)$", re.IGNORECASE)


class ChEBIConnector(BaseConnector):
    source_id = "chebi"
    api = "https://www.ebi.ac.uk/chebi/backend/api/public"
    page_cap = 100

    def _normalize_entity(self, item: dict[str, Any], prov: Provenance) -> AssertionRecord:
        raw_acc = item.get("chebi_accession") or item.get("id")
        if raw_acc is None or str(raw_acc).strip() == "":
            raise ConnectorError(
                "invalid_response",
                "ChEBI entity lacks 'chebi_accession' or 'id'; no record was fabricated",
                request_urls=[prov.request_url],
            )
        acc_str = str(raw_acc).strip()
        chebi_curie = acc_str.upper() if acc_str.upper().startswith("CHEBI:") else f"CHEBI:{acc_str}"
        name = item.get("ascii_name") or item.get("name") or chebi_curie
        chem = item.get("chemical_data") if isinstance(item.get("chemical_data"), dict) else {}
        struct = item.get("default_structure") if isinstance(item.get("default_structure"), dict) else {}

        formula = chem.get("formula") or item.get("formula")
        mass = chem.get("mass") if chem.get("mass") is not None else item.get("mass")
        monoisotopic_mass = (
            chem.get("monoisotopic_mass")
            if chem.get("monoisotopic_mass") is not None
            else item.get("monoisotopic_mass")
        )
        charge = chem.get("charge") if chem.get("charge") is not None else item.get("charge")
        smiles = struct.get("smiles") or item.get("smiles")
        inchi = struct.get("standard_inchi") or item.get("inchi")
        inchikey = struct.get("standard_inchi_key") or item.get("inchikey")

        return AssertionRecord(
            record_id=f"chebi:{chebi_curie}",
            source=self.source_id,
            source_record_id=chebi_curie,
            record_type="compound",
            title=str(name),
            source_url=f"https://www.ebi.ac.uk/chebi/{chebi_curie}",
            taxa=[],
            attributes={
                "chebi_accession": chebi_curie,
                "name": item.get("name"),
                "ascii_name": item.get("ascii_name"),
                "definition": item.get("definition"),
                "stars": item.get("stars"),
                "formula": formula,
                "mass": mass,
                "monoisotopic_mass": monoisotopic_mass,
                "charge": charge,
                "smiles": smiles,
                "standard_inchi": inchi,
                "standard_inchi_key": inchikey,
                "roles_classification": item.get("roles_classification"),
                "database_accessions": item.get("database_accessions"),
            },
            provenance=prov,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip()
        if not raw:
            raise ConnectorError("invalid_query", "ChEBI lookup identifier cannot be blank")

        match = CHEBI_ID_RE.fullmatch(raw)
        if match:
            numeric_id = match.group(1)
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{self.api}/compound/{quote(numeric_id, safe='')}/",
                label="compound-detail",
                query={"chebi_id": f"CHEBI:{numeric_id}"},
            )
            if not isinstance(payload, dict) or not payload:
                return ConnectorResult(
                    records=[],
                    request_urls=[prov.request_url],
                    complete=True,
                    message=f"ChEBI returned no entity for CHEBI:{numeric_id}",
                )
            record = self._normalize_entity(payload, prov)
            return ConnectorResult(
                records=[record][:limit],
                request_urls=[prov.request_url],
                complete=True,
                message=(
                    f"ChEBI entity {record.source_record_id} retrieved; "
                    "chemical roles and ontology links do not imply organism production"
                ),
            )

        page_limit = min(limit, self.page_cap)
        search_term = raw[9:].strip() if raw.lower().startswith("inchikey:") else raw
        params = {"term": search_term, "size": page_limit}
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{self.api}/es_search/",
            label="es-search",
            query=params,
            params=params,
        )
        raw_hits = payload.get("results") or [] if isinstance(payload, dict) else []
        total = payload.get("total") if isinstance(payload, dict) else None
        if isinstance(total, dict):
            total = total.get("value")
        entities = [
            hit.get("_source") if isinstance(hit, dict) and isinstance(hit.get("_source"), dict) else hit
            for hit in raw_hits
        ]
        records = [
            self._normalize_entity(entity, prov)
            for entity in entities[:page_limit]
            if isinstance(entity, dict) and (entity.get("chebi_accession") or entity.get("id"))
        ]
        total_int = int(total) if isinstance(total, int) else len(raw_hits)
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=(total_int <= len(records)) and (limit <= self.page_cap),
            message=(
                f"ChEBI search returned {len(records)} of {total_int} chemical entity candidate(s); "
                "chemical roles do not establish organism origin"
            ),
        )
