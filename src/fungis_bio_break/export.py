"""Wave 4: Analysis-ready local views (Frictionless, RO-Crate 1.1, DuckDB/Parquet).

Every export reconciles record counts and identifiers with records.jsonl and retains
provenance keys (record_id, source, source_record_id, raw_path, raw_sha256).
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from fungis_bio_break import __version__
from fungis_bio_break.models import AssertionRecord, RunManifest

RECORD_COLUMNS = [
    "run_id",
    "record_id",
    "source",
    "source_record_id",
    "record_type",
    "title",
    "source_url",
    "taxa_count",
    "raw_path",
    "raw_sha256",
    "retrieved_at",
    "connector_version",
    "license_note",
    "attributes_json",
]

TAXA_COLUMNS = [
    "run_id",
    "record_id",
    "record_source",
    "taxon_source",
    "scientific_name",
    "source_taxon_id",
    "rank",
    "status",
    "match_type",
    "confidence",
    "ncbi_taxon_id",
    "gbif_usage_key",
    "gbif_checklist_key",
    "raw_sha256",
]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_run(run_dir: Path) -> tuple[RunManifest, list[AssertionRecord]]:
    manifest_path = run_dir / "manifest.json"
    records_path = run_dir / "records.jsonl"
    if not manifest_path.exists() or not records_path.exists():
        raise FileNotFoundError(f"Run directory {run_dir} must contain manifest.json and records.jsonl")
    manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    records = [
        AssertionRecord.model_validate_json(line)
        for line in records_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(records) != manifest.record_count:
        raise ValueError(
            f"Record count mismatch in {run_dir}: manifest.record_count={manifest.record_count}, "
            f"records.jsonl has {len(records)} rows"
        )
    return manifest, records


def export_tabular(run_dir: Path, *, output_dir: Path | None = None) -> tuple[Path, Path, dict[str, int]]:
    """Materialize provenance-preserving records.csv and taxa.csv views from records.jsonl."""

    manifest, records = _load_run(run_dir)
    dest = output_dir or run_dir
    dest.mkdir(parents=True, exist_ok=True)
    records_csv = dest / "records.csv"
    taxa_csv = dest / "taxa.csv"

    taxa_rows = 0
    with records_csv.open("w", encoding="utf-8", newline="") as rec_fh:
        rec_writer = csv.DictWriter(rec_fh, fieldnames=RECORD_COLUMNS, lineterminator="\n")
        rec_writer.writeheader()
        with taxa_csv.open("w", encoding="utf-8", newline="") as tax_fh:
            tax_writer = csv.DictWriter(tax_fh, fieldnames=TAXA_COLUMNS, lineterminator="\n")
            tax_writer.writeheader()
            for rec in records:
                rec_writer.writerow(
                    {
                        "run_id": manifest.run_id,
                        "record_id": rec.record_id,
                        "source": rec.source,
                        "source_record_id": rec.source_record_id,
                        "record_type": rec.record_type,
                        "title": rec.title or "",
                        "source_url": rec.source_url or "",
                        "taxa_count": len(rec.taxa),
                        "raw_path": rec.provenance.raw_path or "",
                        "raw_sha256": rec.provenance.raw_sha256 or "",
                        "retrieved_at": rec.provenance.retrieved_at.isoformat(),
                        "connector_version": rec.provenance.connector_version,
                        "license_note": rec.provenance.license_note,
                        "attributes_json": json.dumps(rec.attributes, sort_keys=True),
                    }
                )
                for taxon in rec.taxa:
                    taxa_rows += 1
                    tax_writer.writerow(
                        {
                            "run_id": manifest.run_id,
                            "record_id": rec.record_id,
                            "record_source": rec.source,
                            "taxon_source": taxon.source,
                            "scientific_name": taxon.scientific_name,
                            "source_taxon_id": taxon.source_taxon_id or "",
                            "rank": taxon.rank or "",
                            "status": taxon.status or "",
                            "match_type": taxon.match_type or "",
                            "confidence": "" if taxon.confidence is None else taxon.confidence,
                            "ncbi_taxon_id": "" if taxon.ncbi_taxon_id is None else taxon.ncbi_taxon_id,
                            "gbif_usage_key": taxon.gbif_usage_key or "",
                            "gbif_checklist_key": taxon.gbif_checklist_key or "",
                            "raw_sha256": rec.provenance.raw_sha256 or "",
                        }
                    )

    # Reconcile CSV row count with JSONL record count.
    with records_csv.open("r", encoding="utf-8", newline="") as check_fh:
        written_rows = sum(1 for _ in csv.DictReader(check_fh))
    if written_rows != len(records):
        raise ValueError(
            f"Export reconciliation failed: wrote {written_rows} CSV rows for {len(records)} JSONL records"
        )

    from fungis_bio_break.schema_manifest import write_export_variables_manifest

    write_export_variables_manifest(dest, run_dir=run_dir)
    return records_csv, taxa_csv, {"records": len(records), "taxa": taxa_rows}


def export_frictionless(run_dir: Path, *, output_dir: Path | None = None) -> Path:
    """Export a validated Frictionless Data Package descriptor (datapackage.json)."""

    manifest, records = _load_run(run_dir)
    dest = output_dir or run_dir
    records_csv, taxa_csv, counts = export_tabular(run_dir, output_dir=dest)

    resources: list[dict[str, Any]] = [
        {
            "name": "records",
            "profile": "tabular-data-resource",
            "path": records_csv.name,
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "bytes": records_csv.stat().st_size,
            "hash": f"sha256:{_sha256_file(records_csv)}",
            "schema": {
                "fields": [
                    {"name": col, "type": "integer" if col == "taxa_count" else "string"} for col in RECORD_COLUMNS
                ],
                "primaryKey": "record_id",
            },
        },
        {
            "name": "taxa",
            "profile": "tabular-data-resource",
            "path": taxa_csv.name,
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "bytes": taxa_csv.stat().st_size,
            "hash": f"sha256:{_sha256_file(taxa_csv)}",
            "schema": {
                "fields": [
                    {
                        "name": col,
                        "type": (
                            "number"
                            if col == "confidence"
                            else "integer"
                            if col == "ncbi_taxon_id"
                            else "string"
                        ),
                    }
                    for col in TAXA_COLUMNS
                ],
            },
        },
    ]

    if dest == run_dir:
        for fname, media in (
            ("records.jsonl", "application/x-ndjson"),
            ("statuses.json", "application/json"),
            ("variables_schema.txt", "text/plain"),
            ("manifest.json", "application/json"),
        ):
            fpath = run_dir / fname
            if fpath.exists():
                resources.append(
                    {
                        "name": fname.replace(".", "_"),
                        "path": fname,
                        "mediatype": media,
                        "bytes": fpath.stat().st_size,
                        "hash": f"sha256:{_sha256_file(fpath)}",
                    }
                )

    package = {
        "profile": "tabular-data-package",
        "name": f"fungis-bio-break-{manifest.run_id.lower()}",
        "title": f"Fungi's Bio Break run {manifest.run_id}",
        "description": (
            f"Provenance-preserving tabular export for command '{manifest.command}'. "
            "Records are source assertions; inspect upstream licenses before redistribution."
        ),
        "version": __version__,
        "created": manifest.completed_at.isoformat(),
        "sources": [
            {"title": st.source, "path": st.request_urls[0]}
            for st in manifest.statuses
            if st.request_urls
        ],
        "x-fungis-bio-break": {
            "run_id": manifest.run_id,
            "reconciled_record_count": counts["records"],
            "reconciled_taxa_count": counts["taxa"],
            "jsonl_record_count": len(records),
            "limitations": manifest.limitations,
        },
        "resources": resources,
    }
    descriptor_path = dest / "datapackage.json"
    descriptor_path.write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
    from fungis_bio_break.schema_manifest import write_export_variables_manifest

    write_export_variables_manifest(dest, run_dir=run_dir)
    return descriptor_path


def export_rocrate(run_dir: Path, *, output_dir: Path | None = None) -> Path:
    """Export an RO-Crate 1.1 JSON-LD metadata descriptor (ro-crate-metadata.json)."""

    manifest, records = _load_run(run_dir)
    dest = output_dir or run_dir
    dest.mkdir(parents=True, exist_ok=True)
    from fungis_bio_break.schema_manifest import write_export_variables_manifest

    var_txt = write_export_variables_manifest(dest, run_dir=run_dir)

    has_part: list[dict[str, str]] = []
    file_entities: list[dict[str, Any]] = []

    for fname, media, desc in (
        ("manifest.json", "application/json", "Run manifest with statuses, checksums, and limitations"),
        ("records.jsonl", "application/x-ndjson", f"Normalized assertion records ({len(records)} rows)"),
        ("statuses.json", "application/json", "Per-source execution status and completeness flags"),
        (var_txt.name, "text/plain", "Database variable, column, and schema consolidation manifest"),
    ):
        fpath = (dest / fname) if fname == var_txt.name else (run_dir / fname)
        if fpath.exists():
            has_part.append({"@id": fname})
            file_entities.append(
                {
                    "@id": fname,
                    "@type": "File",
                    "name": fname,
                    "description": desc,
                    "encodingFormat": media,
                    "contentSize": str(fpath.stat().st_size),
                    "sha256": _sha256_file(fpath),
                }
            )

    for raw in manifest.raw_files:
        raw_rel = raw["path"]
        has_part.append({"@id": raw_rel})
        raw_media = "application/xml" if raw_rel.lower().endswith(".xml") else "application/json"
        file_entities.append(
            {
                "@id": raw_rel,
                "@type": "File",
                "name": raw_rel,
                "description": f"Raw upstream HTTP response bytes from {raw['source']}",
                "encodingFormat": raw_media,
                "contentSize": str(raw["bytes"]),
                "sha256": raw["sha256"],
                "url": raw["request_url"],
            }
        )

    software_id = f"https://github.com/zasonic/fungis-bio-break/releases/tag/v{manifest.tool_version}"
    action_id = f"#run-{manifest.run_id}"

    crate = {
        "@context": "https://w3id.org/ro/crate/1.1/context",
        "@graph": [
            {
                "@type": "CreativeWork",
                "@id": "ro-crate-metadata.json",
                "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"},
                "about": {"@id": "./"},
            },
            {
                "@id": "./",
                "@type": "Dataset",
                "name": f"Fungi's Bio Break Run {manifest.run_id}",
                "description": (
                    f"Federated provenance-preserving collection for '{manifest.command}'. "
                    "Upstream data retain their original rights and attribution requirements."
                ),
                "datePublished": manifest.completed_at.isoformat(),
                "license": "Upstream data retain original source licenses; software is MIT.",
                "hasPart": has_part,
                "mentions": [{"@id": action_id}],
            },
            {
                "@id": software_id,
                "@type": "SoftwareApplication",
                "name": manifest.tool,
                "version": manifest.tool_version,
                "url": "https://github.com/zasonic/fungis-bio-break",
            },
            {
                "@id": action_id,
                "@type": "CreateAction",
                "name": manifest.command,
                "startTime": manifest.started_at.isoformat(),
                "endTime": manifest.completed_at.isoformat(),
                "instrument": {"@id": software_id},
                "result": [{"@id": item["@id"]} for item in has_part],
            },
            *file_entities,
        ],
    }
    crate_path = dest / "ro-crate-metadata.json"
    crate_path.write_text(json.dumps(crate, indent=2) + "\n", encoding="utf-8")
    return crate_path


def export_duckdb(
    run_dir: Path,
    *,
    output_dir: Path | None = None,
    write_parquet: bool = False,
) -> dict[str, Any]:
    """Create a local DuckDB database (and optional Parquet files) from a run directory.

    Requires optional dependency: pip install 'fungis-bio-break[analytics]'
    """

    try:
        import duckdb  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(
            "DuckDB export requires optional analytics dependencies: pip install 'fungis-bio-break[analytics]'"
        ) from exc

    manifest, records = _load_run(run_dir)
    dest = output_dir or run_dir
    records_csv, taxa_csv, counts = export_tabular(run_dir, output_dir=dest)
    db_path = dest / "run.duckdb"
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    try:
        con.execute("CREATE TABLE records AS SELECT * FROM read_csv_auto(?, header=true)", [str(records_csv)])
        con.execute("CREATE TABLE taxa AS SELECT * FROM read_csv_auto(?, header=true)", [str(taxa_csv)])
        db_count = con.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        if db_count != len(records):
            raise ValueError(f"DuckDB reconciliation failed: table has {db_count} rows vs {len(records)} JSONL records")
        outputs: dict[str, Any] = {
            "duckdb": str(db_path),
            "records": counts["records"],
            "taxa": counts["taxa"],
        }
        if write_parquet:
            rec_pq = dest / "records.parquet"
            tax_pq = dest / "taxa.parquet"
            con.execute("COPY records TO ? (FORMAT PARQUET)", [str(rec_pq)])
            con.execute("COPY taxa TO ? (FORMAT PARQUET)", [str(tax_pq)])
            outputs["records_parquet"] = str(rec_pq)
            outputs["taxa_parquet"] = str(tax_pq)
    finally:
        con.close()
    from fungis_bio_break.schema_manifest import write_export_variables_manifest

    var_txt = write_export_variables_manifest(dest, run_dir=run_dir)
    outputs["variables_manifest"] = str(var_txt)
    return outputs
