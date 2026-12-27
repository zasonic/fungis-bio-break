"""ChEMBL REST API connector for molecule, target, and curated bioactivity lookups.

Molecule and bioactivity lookups never infer organism production; assay type, target confidence,
target organism, standard units, and pChEMBL values are retained verbatim for downstream audit.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance, TaxonAssertion

CHEMBL_ID_RE = re.compile(r"^CHEMBL\d+$", re.IGNORECASE)
INCHIKEY_RE = re.compile(r"^[A-Za-z]{14}-[A-Za-z]{10}-[A-Za-z]$")


class ChEMBLConnector(BaseConnector):
    source_id = "chembl"
    api = "https://www.ebi.ac.uk/chembl/api/data"
    page_cap = 100

    def _normalize_molecule(self, item: dict[str, Any], prov: Provenance) -> AssertionRecord:
        chembl_id = item.get("molecule_chembl_id")
        if not chembl_id:
            raise ConnectorError(
                "invalid_response",
                "ChEMBL molecule record lacks 'molecule_chembl_id'; no record was fabricated",
                request_urls=[prov.request_url],
            )
        cid_str = str(chembl_id)
        props = item.get("molecule_properties") or {}
        structs = item.get("molecule_structures") or {}
        pref_name = item.get("pref_name")
        return AssertionRecord(
            record_id=f"chembl:{cid_str}",
            source=self.source_id,
            source_record_id=cid_str,
            record_type="compound",
            title=str(pref_name) if pref_name else cid_str,
            source_url=f"https://www.ebi.ac.uk/chembl/compound_report_card/{cid_str}/",
            taxa=[],
            attributes={
                "molecule_chembl_id": cid_str,
                "pref_name": pref_name,
                "molecule_type": item.get("molecule_type"),
                "max_phase": item.get("max_phase"),
                "first_approval": item.get("first_approval"),
                "natural_product": item.get("natural_product"),
                "canonical_smiles": structs.get("canonical_smiles"),
                "standard_inchi_key": structs.get("standard_inchi_key"),
                "full_molformula": props.get("full_molformula"),
                "full_mwt": props.get("full_mwt"),
                "alogp": props.get("alogp"),
                "psa": props.get("psa"),
                "atc_classifications": item.get("atc_classifications") or [],
            },
            provenance=prov,
        )

    def _normalize_target(self, item: dict[str, Any], prov: Provenance) -> AssertionRecord:
        target_id = item.get("target_chembl_id")
        if not target_id:
            raise ConnectorError(
                "invalid_response",
                "ChEMBL target record lacks 'target_chembl_id'; no record was fabricated",
                request_urls=[prov.request_url],
            )
        tid_str = str(target_id)
        organism = item.get("organism")
        tax_id = item.get("tax_id")
        ncbi_int = (
            int(tax_id)
            if isinstance(tax_id, int) or (isinstance(tax_id, str) and tax_id.isdigit())
            else None
        )
        taxa = (
            [
                TaxonAssertion(
                    scientific_name=str(organism),
                    source=self.source_id,
                    source_taxon_id=str(ncbi_int) if ncbi_int is not None else None,
                    ncbi_taxon_id=ncbi_int,
                )
            ]
            if organism
            else []
        )
        components = item.get("target_components") or []
        accessions = [c.get("accession") for c in components if isinstance(c, dict) and c.get("accession")]
        return AssertionRecord(
            record_id=f"chembl:target:{tid_str}",
            source=self.source_id,
            source_record_id=tid_str,
            record_type="target",
            title=str(item.get("pref_name") or tid_str),
            source_url=f"https://www.ebi.ac.uk/chembl/target_report_card/{tid_str}/",
            taxa=taxa,
            attributes={
                "target_chembl_id": tid_str,
                "pref_name": item.get("pref_name"),
                "target_type": item.get("target_type"),
                "organism": organism,
                "tax_id": ncbi_int,
                "component_accessions": accessions,
            },
            provenance=prov,
        )

    def _normalize_activity(self, item: dict[str, Any], prov: Provenance) -> AssertionRecord:
        act_id = item.get("activity_id")
        if act_id is None:
            raise ConnectorError(
                "invalid_response",
                "ChEMBL activity record lacks 'activity_id'; no record was fabricated",
                request_urls=[prov.request_url],
            )
        act_str = str(act_id)
        mol_id = item.get("molecule_chembl_id")
        target_name = item.get("target_pref_name") or item.get("target_chembl_id")
        std_type = item.get("standard_type") or item.get("type")
        title_parts = (str(mol_id or ""), str(std_type or "activity"), str(target_name or ""))
        title = " ".join(part for part in title_parts if part)
        return AssertionRecord(
            record_id=f"chembl:activity:{act_str}",
            source=self.source_id,
            source_record_id=act_str,
            record_type="bioactivity",
            title=title or f"ChEMBL activity {act_str}",
            source_url=(
                f"https://www.ebi.ac.uk/chembl/compound_report_card/{mol_id}/"
                if mol_id
                else "https://www.ebi.ac.uk/chembl/"
            ),
            # Never assign assay target organism as compound producer taxon; keep target_organism in attributes.
            taxa=[],
            attributes={
                "activity_id": act_id,
                "molecule_chembl_id": mol_id,
                "molecule_pref_name": item.get("molecule_pref_name"),
                "target_chembl_id": item.get("target_chembl_id"),
                "target_pref_name": item.get("target_pref_name"),
                "target_organism": item.get("target_organism"),
                "target_tax_id": item.get("target_tax_id"),
                "assay_chembl_id": item.get("assay_chembl_id"),
                "assay_type": item.get("assay_type"),
                "assay_description": item.get("assay_description"),
                "bao_endpoint": item.get("bao_endpoint"),
                "bao_label": item.get("bao_label"),
                "standard_type": std_type,
                "standard_relation": item.get("standard_relation"),
                "standard_value": item.get("standard_value"),
                "standard_units": item.get("standard_units"),
                "pchembl_value": item.get("pchembl_value"),
                "data_validity_comment": item.get("data_validity_comment"),
                "document_chembl_id": item.get("document_chembl_id"),
            },
            provenance=prov,
        )

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip()
        if not raw:
            raise ConnectorError("invalid_query", "ChEMBL lookup identifier cannot be blank")

        page_limit = min(limit, self.page_cap)
        lower = raw.lower()

        if lower.startswith("target:"):
            target_val = raw[7:].strip()
            if CHEMBL_ID_RE.fullmatch(target_val):
                tid = target_val.upper()
                payload, prov = self._request_json(
                    ctx,
                    "GET",
                    f"{self.api}/target/{quote(tid, safe='')}.json",
                    label="target-detail",
                    query={"target_chembl_id": tid},
                )
                records = [self._normalize_target(payload, prov)] if isinstance(payload, dict) and payload else []
                return ConnectorResult(
                    records=records[:limit],
                    request_urls=[prov.request_url],
                    complete=True,
                    message="ChEMBL target metadata retrieved; inspect target_type and component accessions",
                )
            params = {"q": target_val, "limit": page_limit}
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{self.api}/target/search.json",
                label="target-search",
                query=params,
                params=params,
            )
            items = payload.get("targets") or [] if isinstance(payload, dict) else []
            total = (payload.get("page_meta") or {}).get("total_count") if isinstance(payload, dict) else None
            records = [self._normalize_target(item, prov) for item in items[:page_limit] if isinstance(item, dict)]
            total_int = int(total) if isinstance(total, int) else len(items)
            return ConnectorResult(
                records=records,
                request_urls=[prov.request_url],
                complete=(total_int <= len(records)) and (limit <= self.page_cap),
                message=f"ChEMBL target search returned {len(records)} of {total_int} target(s)",
            )

        if lower.startswith("activity:"):
            rest = raw[9:].strip()
            if rest.lower().startswith("target:"):
                tid = rest[7:].strip().upper()
                params = {"target_chembl_id": tid, "limit": page_limit}
            else:
                mid = rest.upper()
                params = {"molecule_chembl_id": mid, "limit": page_limit}
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{self.api}/activity.json",
                label="activities",
                query=params,
                params=params,
            )
            items = payload.get("activities") or [] if isinstance(payload, dict) else []
            total = (payload.get("page_meta") or {}).get("total_count") if isinstance(payload, dict) else None
            records = [self._normalize_activity(item, prov) for item in items[:page_limit] if isinstance(item, dict)]
            total_int = int(total) if isinstance(total, int) else len(items)
            return ConnectorResult(
                records=records,
                request_urls=[prov.request_url],
                complete=(total_int <= len(records)) and (limit <= self.page_cap),
                message=(
                    f"ChEMBL returned {len(records)} of {total_int} bioactivity measurement(s); "
                    "assay type, units, and target organism are retained; activity alone does not establish mechanism"
                ),
            )

        mol_candidate = raw[9:].strip() if lower.startswith("molecule:") else raw
        if CHEMBL_ID_RE.fullmatch(mol_candidate):
            cid = mol_candidate.upper()
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{self.api}/molecule/{quote(cid, safe='')}.json",
                label="molecule-detail",
                query={"molecule_chembl_id": cid},
            )
            records = [self._normalize_molecule(payload, prov)] if isinstance(payload, dict) and payload else []
            return ConnectorResult(
                records=records[:limit],
                request_urls=[prov.request_url],
                complete=True,
                message="ChEMBL molecule identity retrieved; no organism origin or mechanism is inferred",
            )

        ik_candidate = raw[9:].strip() if lower.startswith("inchikey:") else raw
        if lower.startswith("inchikey:") or INCHIKEY_RE.fullmatch(ik_candidate):
            if not INCHIKEY_RE.fullmatch(ik_candidate):
                raise ConnectorError("invalid_query", f"Invalid ChEMBL InChIKey '{raw}'")
            params = {"molecule_structures__standard_inchi_key": ik_candidate.upper(), "limit": page_limit}
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{self.api}/molecule.json",
                label="molecule-inchikey",
                query=params,
                params=params,
            )
        else:
            params = {"q": raw, "limit": page_limit}
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{self.api}/molecule/search.json",
                label="molecule-search",
                query=params,
                params=params,
            )

        items = payload.get("molecules") or [] if isinstance(payload, dict) else []
        total = (payload.get("page_meta") or {}).get("total_count") if isinstance(payload, dict) else None
        records = [self._normalize_molecule(item, prov) for item in items[:page_limit] if isinstance(item, dict)]
        total_int = int(total) if isinstance(total, int) else len(items)
        return ConnectorResult(
            records=records,
            request_urls=[prov.request_url],
            complete=(total_int <= len(records)) and (limit <= self.page_cap),
            message=(
                f"ChEMBL returned {len(records)} of {total_int} matching molecule(s); "
                "no organism origin or biological mechanism is inferred"
            ),
        )
