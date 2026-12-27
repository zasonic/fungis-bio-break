"""PubChem compound lookup by name, CID, or InChIKey without inferring organism origin."""

from __future__ import annotations

import re
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord

INCHIKEY_RE = re.compile(r"^[A-Za-z]{14}-[A-Za-z]{10}-[A-Za-z]$")
CID_LIST_RE = re.compile(r"^\d+(,\d+)*$")


class PubChemConnector(BaseConnector):
    source_id = "pubchem"
    api = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound"

    def _resolve_namespace(self, identifier: str, explicit: str | None) -> tuple[str, str]:
        raw = identifier.strip()
        if not raw:
            raise ConnectorError("invalid_query", "PubChem lookup identifier cannot be blank")

        namespace = (explicit or "auto").strip().lower()
        if namespace not in {"auto", "name", "cid", "inchikey"}:
            raise ConnectorError("invalid_query", f"Unsupported PubChem namespace '{namespace}'")

        if namespace == "auto":
            lower = raw.lower()
            if lower.startswith("cid:"):
                namespace = "cid"
                value = raw[4:].strip()
            elif lower.startswith("inchikey:"):
                namespace = "inchikey"
                value = raw[9:].strip().upper()
            elif INCHIKEY_RE.fullmatch(raw):
                namespace = "inchikey"
                value = raw.upper()
            else:
                namespace = "name"
                value = raw
        elif namespace == "cid":
            value = raw[4:].strip() if raw.lower().startswith("cid:") else raw
        elif namespace == "inchikey":
            value = (raw[9:].strip() if raw.lower().startswith("inchikey:") else raw).upper()
        else:
            value = raw

        if not value:
            raise ConnectorError("invalid_query", f"PubChem {namespace} identifier value cannot be empty")
        if namespace == "cid" and not CID_LIST_RE.fullmatch(value):
            raise ConnectorError("invalid_query", f"PubChem CID namespace requires numeric CID(s), got '{value}'")
        if namespace == "inchikey" and not INCHIKEY_RE.fullmatch(value):
            raise ConnectorError("invalid_query", f"PubChem InChIKey namespace requires 27-character key, got '{raw}'")
        return namespace, value

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        explicit_ns = ctx.options.get("compound_namespace")
        namespace, value = self._resolve_namespace(
            identifier,
            str(explicit_ns) if explicit_ns is not None else None,
        )
        properties = "Title,MolecularFormula,MolecularWeight,InChIKey,XLogP,TPSA"
        safe_chars = "," if namespace == "cid" else ""
        url = f"{self.api}/{namespace}/{quote(value, safe=safe_chars)}/property/{properties}/JSON"
        query = {
            "compound_name_or_identifier": identifier,
            "namespace": namespace,
            "resolved_value": value,
            "properties": properties.split(","),
        }
        payload, prov = self._request_json(ctx, "GET", url, label="compound-properties", query=query)
        records: list[AssertionRecord] = []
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
                    attributes={
                        "query_namespace": namespace,
                        **{k: v for k, v in item.items() if k != "CID"},
                    },
                    provenance=prov,
                )
            )
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=len(properties_found) <= limit,
            message=(
                f"Compound identity only ({namespace}); {len(records)} of {len(properties_found)} returned CIDs "
                "were normalized; no fungal origin or bioactivity is inferred"
            ),
        )
