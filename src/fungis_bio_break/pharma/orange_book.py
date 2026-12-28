"""FDA Orange Book (tilde-delimited ZIP/directory) bulk regulatory loader.

Ingests `products.txt`, `patent.txt`, and `exclusivity.txt` from the official U.S. FDA
Orange Book archive (`https://www.fda.gov/media/76860/download`) into `PharmaWarehouse`
(`regulatory_documents` and `approval_decisions`) with bitemporal `prediction_cutoff`
filtering and dual source/warehouse `.txt` variable manifests.
"""

from __future__ import annotations

import csv
import hashlib
import io
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import Field

from fungis_bio_break import __version__
from fungis_bio_break.models import AssertionRecord, Provenance, StrictModel, utc_now
from fungis_bio_break.pharma.models import CanonicalDrug
from fungis_bio_break.pharma.resolution import PharmaceuticalEntityResolver
from fungis_bio_break.pharma.warehouse import PharmaWarehouse, parse_flexible_date
from fungis_bio_break.schema_manifest import generate_variables_manifest

ORANGE_BOOK_TABLES = ("products", "patent", "exclusivity")


class OrangeBookImportReport(StrictModel):
    schema_version: str = "0.1.0"
    tool_version: str = __version__
    snapshot_path: str
    snapshot_sha256: str
    tables_detected: list[str] = Field(default_factory=list)
    products_scanned: int = 0
    products_matched: int = 0
    products_ingested: int = 0
    patents_linked: int = 0
    exclusivities_linked: int = 0
    temporal_leakage_findings: int = 0
    drugs_resolved: int = 0
    prediction_cutoff: date | None = None
    source_variables_manifest: str
    warehouse_variables_manifest: str | None = None


def _sha256_path(path: Path) -> str:
    hasher = hashlib.sha256()
    if path.is_file():
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    for sub in sorted(p for p in path.rglob("*") if p.is_file() and not p.name.endswith("_variables.txt")):
        if sub.name == "variables_schema.txt":
            continue
        hasher.update(sub.relative_to(path).as_posix().encode("utf-8"))
        with sub.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                hasher.update(chunk)
    return hasher.hexdigest()


def _parse_tilde_rows(text: str) -> list[dict[str, str]]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    delim = "~" if "~" in lines[0] else ("|" if "|" in lines[0] else ",")
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delim)
    return [
        {str(k).strip().lower(): (str(v).strip() if v is not None else "") for k, v in row.items() if k}
        for row in reader
    ]


def _load_orange_book_tables(snapshot_path: Path) -> dict[str, list[dict[str, str]]]:
    if not snapshot_path.exists():
        raise FileNotFoundError(f"Orange Book snapshot path does not exist: {snapshot_path}")

    tables: dict[str, list[dict[str, str]]] = {}
    if snapshot_path.is_file():
        if not zipfile.is_zipfile(snapshot_path):
            raise ValueError(f"Orange Book file must be a .zip archive or extracted directory: {snapshot_path}")
        with zipfile.ZipFile(snapshot_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                stem = Path(info.filename).stem.lower()
                if stem in ORANGE_BOOK_TABLES and Path(info.filename).suffix.lower() in {".txt", ".csv"}:
                    raw = zf.read(info.filename).decode("latin-1", errors="replace")
                    tables[stem] = _parse_tilde_rows(raw)
    else:
        for fpath in sorted(snapshot_path.rglob("*")):
            if not fpath.is_file():
                continue
            stem = fpath.stem.lower()
            if stem in ORANGE_BOOK_TABLES and fpath.suffix.lower() in {".txt", ".csv"}:
                tables[stem] = _parse_tilde_rows(fpath.read_text(encoding="latin-1", errors="replace"))

    if "products" not in tables:
        raise ValueError(f"Orange Book snapshot at {snapshot_path} is missing required 'products.txt'")
    return tables


def _parse_ob_approval_date(raw: str) -> date:
    cleaned = raw.strip()
    if "prior to jan 1, 1982" in cleaned.lower():
        return date(1981, 12, 31)
    return parse_flexible_date(cleaned, fallback=date(1981, 12, 31))


def import_orange_book_snapshot(
    snapshot_path: Path,
    warehouse: PharmaWarehouse,
    *,
    drug_query: str | None = None,
    prediction_cutoff: date | None = None,
    max_products: int | None = None,
) -> OrangeBookImportReport:
    """Load an FDA Orange Book archive into `PharmaWarehouse` with bitemporal cutoff & `.txt` manifests."""

    tables = _load_orange_book_tables(snapshot_path)
    snap_sha = _sha256_path(snapshot_path)
    source_var_txt, _ = generate_variables_manifest([snapshot_path])

    patents_by_key: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for prow in tables.get("patent", []):
        key = (prow.get("appl_type", ""), prow.get("appl_no", ""), prow.get("product_no", ""))
        patents_by_key[key].append(prow)

    excl_by_key: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for erow in tables.get("exclusivity", []):
        key = (erow.get("appl_type", ""), erow.get("appl_no", ""), erow.get("product_no", ""))
        excl_by_key[key].append(erow)

    resolver = PharmaceuticalEntityResolver()
    target_drug: CanonicalDrug | None = None
    target_terms: list[str] = []
    if drug_query:
        target_drug, _ = resolver.resolve_drug(drug_query)
        target_terms = [
            t.strip().lower()
            for t in dict.fromkeys(
                [
                    target_drug.canonical_name,
                    *target_drug.generic_names,
                    *target_drug.brand_names,
                    *target_drug.fda_application_numbers,
                ]
            )
            if t and len(t.strip()) >= 3
        ]

    provenance = Provenance(
        source="fda-orange-book",
        source_homepage=(
            "https://www.fda.gov/drugs/drug-approvals-and-databases/"
            "approved-drug-products-therapeutic-equivalence-evaluations-orange-book"
        ),
        request_url=f"file://{snapshot_path.resolve().as_posix()}",
        query={"drug_query": drug_query},
        raw_path=snapshot_path.name,
        raw_sha256=snap_sha,
        connector_version=__version__,
        license_note="Public domain (U.S. FDA Orange Book open regulatory dataset)",
    )

    records_by_drug: dict[str, tuple[CanonicalDrug, list[AssertionRecord]]] = {}
    scanned = 0
    matched = 0
    patents_linked = 0
    exclusivities_linked = 0

    for row in tables["products"]:
        scanned += 1
        appl_type = row.get("appl_type", "").upper()
        appl_no = row.get("appl_no", "")
        prod_no = row.get("product_no", "")
        if not appl_no:
            continue
        app_id = f"{'NDA' if appl_type == 'N' else 'ANDA' if appl_type == 'A' else appl_type}{appl_no}"
        ingredient = row.get("ingredient", "")
        trade_name = row.get("trade_name", "")

        if target_drug is not None:
            hay = f"{ingredient} {trade_name} {app_id}".lower()
            if not any(term in hay for term in target_terms):
                continue
            resolved_drug = target_drug
        else:
            resolved_drug, _ = resolver.resolve_drug(ingredient or trade_name or app_id, fda_app=app_id)

        matched += 1
        key = (row.get("appl_type", ""), appl_no, prod_no)
        p_list = patents_by_key.get(key, [])
        e_list = excl_by_key.get(key, [])
        patents_linked += len(p_list)
        exclusivities_linked += len(e_list)

        approval_dt = _parse_ob_approval_date(row.get("approval_date", ""))
        rec_id = f"fda-orange-book:{app_id}-{prod_no or '001'}"
        attrs: dict[str, Any] = {
            "application_number": app_id,
            "appl_type": appl_type,
            "appl_no": appl_no,
            "product_no": prod_no,
            "ingredient": ingredient,
            "trade_name": trade_name,
            "df_route": row.get("df;route", ""),
            "strength": row.get("strength", ""),
            "te_code": row.get("te_code", ""),
            "rld": row.get("rld", ""),
            "rs": row.get("rs", ""),
            "marketing_status_type": row.get("type", ""),
            "sponsor_name": row.get("applicant_full_name") or row.get("applicant") or None,
            "approval_date": approval_dt.isoformat(),
            "public_date": approval_dt.isoformat(),
            "submission_status": "APPROVED" if row.get("type", "").upper() != "DISCN" else "DISCONTINUED",
            "patents": [
                {
                    "patent_no": p.get("patent_no"),
                    "expire_date": p.get("patent_expire_date_text"),
                    "drug_substance_flag": p.get("drug_substance_flag"),
                    "drug_product_flag": p.get("drug_product_flag"),
                    "patent_use_code": p.get("patent_use_code"),
                }
                for p in p_list
            ],
            "exclusivities": [
                {
                    "exclusivity_code": e.get("exclusivity_code"),
                    "exclusivity_date": e.get("exclusivity_date"),
                }
                for e in e_list
            ],
        }
        rec = AssertionRecord(
            record_id=rec_id,
            source="fda-orange-book",
            source_record_id=f"{app_id}-{prod_no or '001'}",
            record_type="fda_orange_book_product",
            title=f"{trade_name or ingredient} ({app_id} Product {prod_no or '001'})",
            source_url=provenance.source_homepage,
            taxa=[],
            attributes=attrs,
            provenance=provenance,
        )
        bucket = records_by_drug.setdefault(resolved_drug.drug_id, (resolved_drug, []))
        bucket[1].append(rec)

        if max_products is not None and matched >= max_products:
            break

    ingested = 0
    leakage_total = 0
    for _, (drug_obj, drug_recs) in records_by_drug.items():
        warehouse.upsert_drug(drug_obj)
        if prediction_cutoff is not None:
            eligible, findings = warehouse.audit_temporal_leakage(drug_recs, prediction_cutoff)
            leakage_total += len(findings)
        else:
            eligible = drug_recs
        if eligible:
            counts = warehouse.ingest_assertion_records(eligible, drug_id=drug_obj.drug_id)
            ingested += counts.get("regulatory_documents", 0)

    warehouse.record_audit_event(
        "fda_orange_book_imported",
        "orange_book_loader",
        "fda_orange_book_snapshot",
        snap_sha[:16],
        {
            "snapshot_path": str(snapshot_path),
            "products_scanned": scanned,
            "products_matched": matched,
            "products_ingested": ingested,
            "prediction_cutoff": prediction_cutoff.isoformat() if prediction_cutoff else None,
            "recorded_at": utc_now().isoformat(),
        },
    )
    wh_var_txt = warehouse.write_variables_manifest()

    return OrangeBookImportReport(
        snapshot_path=str(snapshot_path),
        snapshot_sha256=snap_sha,
        tables_detected=sorted(tables.keys()),
        products_scanned=scanned,
        products_matched=matched,
        products_ingested=ingested,
        patents_linked=patents_linked,
        exclusivities_linked=exclusivities_linked,
        temporal_leakage_findings=leakage_total,
        drugs_resolved=len(records_by_drug),
        prediction_cutoff=prediction_cutoff,
        source_variables_manifest=str(source_var_txt),
        warehouse_variables_manifest=str(wh_var_txt) if wh_var_txt else None,
    )
