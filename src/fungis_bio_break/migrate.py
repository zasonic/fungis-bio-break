"""Automated database migration & consolidation compiler (`fbb migrate`).

Consolidates heterogeneous pulled `RunStore` bundles (`records.jsonl`), Domain Pack
sub-runs, and 38-table SQLite `PharmaWarehouse` files into a unified production target:
- `consolidated.sqlite` (38 bitemporal warehouse tables + universal `assertion_records`
  and `taxon_assertions` tables, verified with `PRAGMA foreign_key_check`),
- RFC-4180 `tables/<table_name>.csv` exports in topological foreign-key order,
- `postgres_pgvector_schema.sql` (idempotent PostgreSQL 16+ / `pgvector` / `pg_trgm` DDL),
- `postgres_copy_load.sql` (ordered `\\copy` bulk-load script),
- `consolidated.duckdb` + `parquet/<table_name>.parquet` (when `duckdb` is installed),
- Master `variables_schema.txt` migration dictionary, and `migration_manifest.json`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from fungis_bio_break import __version__
from fungis_bio_break.models import AssertionRecord, StrictModel, utc_now
from fungis_bio_break.pharma.warehouse import PharmaWarehouse
from fungis_bio_break.schema_manifest import generate_variables_manifest

MigrationDialect = Literal["all", "postgres", "duckdb", "sqlite"]

UNIVERSAL_RUN_DDL = """
CREATE TABLE IF NOT EXISTS assertion_records (
    record_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    source TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    record_type TEXT NOT NULL,
    title TEXT,
    source_url TEXT,
    taxa_count INTEGER NOT NULL DEFAULT 0,
    raw_path TEXT,
    raw_sha256 TEXT,
    retrieved_at TEXT NOT NULL,
    connector_version TEXT NOT NULL,
    license_note TEXT NOT NULL,
    attributes_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS taxon_assertions (
    taxon_row_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    record_id TEXT NOT NULL REFERENCES assertion_records(record_id),
    record_source TEXT NOT NULL,
    taxon_source TEXT NOT NULL,
    scientific_name TEXT NOT NULL,
    source_taxon_id TEXT,
    rank TEXT,
    status TEXT,
    match_type TEXT,
    confidence REAL,
    ncbi_taxon_id INTEGER,
    gbif_usage_key TEXT,
    gbif_checklist_key TEXT,
    raw_sha256 TEXT
);
"""


class MigrationTableSummary(StrictModel):
    table_name: str
    row_count: int
    column_count: int
    csv_path: str | None = None
    parquet_path: str | None = None


class MigrationBundleManifest(StrictModel):
    schema_version: str = "0.1.0"
    tool_version: str = __version__
    generated_at: str
    dialect: MigrationDialect
    embedding_dim: int
    input_targets: list[str]
    sqlite_sources_merged: int
    run_bundles_merged: int
    consolidated_sqlite: str
    postgres_schema_sql: str | None = None
    postgres_copy_sql: str | None = None
    duckdb_path: str | None = None
    variables_manifest_txt: str
    foreign_key_violations: int = 0
    total_rows: int = 0
    tables: list[MigrationTableSummary] = Field(default_factory=list)


def _discover_inputs(targets: list[Path]) -> tuple[list[Path], list[Path]]:
    sqlite_files: list[Path] = []
    run_dirs: list[Path] = []
    seen_sq: set[Path] = set()
    seen_rd: set[Path] = set()

    def _add_sq(p: Path) -> None:
        rp = p.resolve()
        if rp not in seen_sq:
            seen_sq.add(rp)
            sqlite_files.append(p)

    def _add_rd(d: Path) -> None:
        rd = d.resolve()
        if rd not in seen_rd:
            seen_rd.add(rd)
            run_dirs.append(d)

    for target in targets:
        if not target.exists():
            raise FileNotFoundError(f"Migration target does not exist: {target}")
        if target.is_file():
            if target.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
                _add_sq(target)
            continue
        if (target / "manifest.json").exists() and (target / "records.jsonl").exists():
            _add_rd(target)
            continue
        for sq in sorted(target.rglob("*.sqlite")):
            _add_sq(sq)
        for mf in sorted(target.rglob("manifest.json")):
            if (mf.parent / "records.jsonl").exists():
                _add_rd(mf.parent)

    return sqlite_files, run_dirs


def _list_relational_tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        """
        SELECT name, COALESCE(sql, '') AS sql
        FROM sqlite_master
        WHERE type = 'table'
          AND name NOT LIKE 'sqlite_%'
          AND name NOT LIKE 'fts_evidence_%'
        ORDER BY name
        """
    ).fetchall()
    return [str(r["name"]) for r in rows if "using fts5" not in str(r["sql"]).lower()]


def _topological_table_order(conn: sqlite3.Connection, tables: list[str]) -> list[str]:
    table_set = set(tables)
    deps: dict[str, set[str]] = defaultdict(set)
    for tbl in tables:
        for fk in conn.execute(f'PRAGMA foreign_key_list("{tbl}")').fetchall():
            parent = str(fk["table"])
            if parent in table_set and parent != tbl:
                deps[tbl].add(parent)

    ordered: list[str] = []
    remaining = set(tables)
    while remaining:
        ready = sorted(t for t in remaining if not (deps[t] & remaining))
        if not ready:
            # Break any unforeseen cycle deterministically
            ready = [sorted(remaining)[0]]
        ordered.extend(ready)
        remaining -= set(ready)
    return ordered


def _pg_type(col_name: str, sqlite_type: str) -> str:
    low_name = col_name.lower()
    low_type = sqlite_type.upper()
    if low_name.endswith("_json"):
        return "JSONB"
    if "INT" in low_type:
        return "BIGINT"
    if any(k in low_type for k in ("REAL", "FLOA", "DOUB")):
        return "DOUBLE PRECISION"
    if "BLOB" in low_type:
        return "BYTEA"
    return "TEXT"


def _build_postgres_ddl(conn: sqlite3.Connection, ordered_tables: list[str], embedding_dim: int) -> str:
    lines: list[str] = [
        "-- Fungi's Bio Break automated PostgreSQL 16+ & pgvector schema",
        f"-- Generated by fbb migrate v{__version__} at {utc_now().isoformat()}",
        "",
        "CREATE EXTENSION IF NOT EXISTS vector;",
        "CREATE EXTENSION IF NOT EXISTS pg_trgm;",
        "",
    ]
    for tbl in ordered_tables:
        col_rows = conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()
        fk_rows = conn.execute(f'PRAGMA foreign_key_list("{tbl}")').fetchall()
        pk_cols = [
            str(c["name"])
            for c in sorted((r for r in col_rows if int(r["pk"]) > 0), key=lambda r: int(r["pk"]))
        ]
        fk_by_col: dict[str, str] = {}
        for fk in fk_rows:
            fk_by_col[str(fk["from"])] = f'REFERENCES "{fk["table"]}"("{fk["to"]}")'

        col_defs: list[str] = []
        for col in col_rows:
            cname = str(col["name"])
            pg_t = _pg_type(cname, str(col["type"] or "TEXT"))
            parts = [f'    "{cname}" {pg_t}']
            if int(col["notnull"]):
                parts.append("NOT NULL")
            if col["dflt_value"] is not None:
                dflt = str(col["dflt_value"]).strip()
                if pg_t == "JSONB" and dflt.startswith("'") and dflt.endswith("'"):
                    parts.append(f"DEFAULT {dflt}::jsonb")
                elif pg_t == "BIGINT" and dflt in {"0", "1"}:
                    parts.append(f"DEFAULT {dflt}")
                else:
                    parts.append(f"DEFAULT {dflt}")
            if len(pk_cols) == 1 and cname == pk_cols[0]:
                parts.append("PRIMARY KEY")
            if cname in fk_by_col and fk_by_col[cname].split('"')[1] in ordered_tables:
                parts.append(fk_by_col[cname])
            col_defs.append(" ".join(parts))

        if len(pk_cols) > 1:
            pk_list = ", ".join(f'"{c}"' for c in pk_cols)
            col_defs.append(f"    PRIMARY KEY ({pk_list})")

        lines.append(f'CREATE TABLE IF NOT EXISTS "{tbl}" (')
        lines.append(",\n".join(col_defs))
        lines.append(");")
        lines.append("")

    # Vector embeddings & fuzzy trigram indexes for hybrid medical retrieval
    lines.extend(
        [
            'CREATE TABLE IF NOT EXISTS "evidence_embeddings" (',
            '    "doc_id" TEXT PRIMARY KEY,',
            '    "drug_id" TEXT REFERENCES "drugs"("drug_id"),',
            '    "model_id" TEXT NOT NULL,',
            '    "pinned_revision" TEXT NOT NULL,',
            '    "public_date" TEXT,',
            f'    "embedding" vector({embedding_dim}) NOT NULL',
            ");",
            "",
            'CREATE INDEX IF NOT EXISTS "idx_evidence_embeddings_hnsw"',
            '    ON "evidence_embeddings" USING hnsw ("embedding" vector_cosine_ops);',
            'CREATE INDEX IF NOT EXISTS "idx_drug_aliases_trgm"',
            '    ON "drug_aliases" USING gin ("alias_name" gin_trgm_ops);',
            "",
        ]
    )
    return "\n".join(lines)


def _build_postgres_copy_sql(ordered_tables: list[str], table_rows: dict[str, int]) -> str:
    lines = [
        "-- Ordered PostgreSQL \\copy bulk-load script (parent tables precede foreign-key children)",
        f"-- Generated by fbb migrate v{__version__}",
        "BEGIN;",
        "",
    ]
    for tbl in ordered_tables:
        if table_rows.get(tbl, 0) == 0:
            lines.append(f"-- {tbl}: 0 rows (skipped)")
            continue
        lines.append(f'\\copy "{tbl}" FROM \'tables/{tbl}.csv\' WITH (FORMAT csv, HEADER true, NULL \'\');')
    lines.extend(["", "COMMIT;", ""])
    return "\n".join(lines)


def compile_migration_bundle(
    targets: list[Path],
    *,
    output_dir: Path,
    dialect: MigrationDialect = "all",
    embedding_dim: int = 768,
) -> MigrationBundleManifest:
    """Merge heterogeneous runs and SQLite warehouses into SQLite, CSV, PostgreSQL+pgvector, and DuckDB outputs."""

    if embedding_dim <= 0:
        raise ValueError("embedding_dim must be a positive integer")

    sqlite_sources, run_dirs = _discover_inputs(targets)
    if not sqlite_sources and not run_dirs:
        raise ValueError("No SQLite warehouses or RunStore bundles found under provided targets")

    output_dir.mkdir(parents=True, exist_ok=True)
    cons_db_path = output_dir / "consolidated.sqlite"
    if cons_db_path.exists():
        cons_db_path.unlink()

    with PharmaWarehouse(cons_db_path) as dest_wh:
        with dest_wh.conn:
            dest_wh.conn.executescript(UNIVERSAL_RUN_DDL)

        all_tables = _list_relational_tables(dest_wh.conn)
        ordered_tables = _topological_table_order(dest_wh.conn, all_tables)

        # 1. Merge SQLite warehouses in FK parent-before-child order
        for sq_path in sqlite_sources:
            src_conn = sqlite3.connect(str(sq_path))
            src_conn.row_factory = sqlite3.Row
            try:
                src_tables = set(_list_relational_tables(src_conn))
                for tbl in ordered_tables:
                    if tbl == "schema_migrations" or tbl not in src_tables:
                        continue
                    dest_cols = [str(c["name"]) for c in dest_wh.conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                    src_cols = {str(c["name"]) for c in src_conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()}
                    shared = [c for c in dest_cols if c in src_cols]
                    if not shared:
                        continue
                    col_list_sql = ", ".join(f'"{c}"' for c in shared)
                    q_marks = ", ".join("?" for _ in shared)
                    rows = src_conn.execute(f'SELECT {col_list_sql} FROM "{tbl}"').fetchall()  # noqa: S608
                    if rows:
                        with dest_wh.conn:
                            dest_wh.conn.executemany(
                                f'INSERT OR IGNORE INTO "{tbl}" ({col_list_sql}) VALUES ({q_marks})',  # noqa: S608
                                [tuple(r[c] for c in shared) for r in rows],
                            )
            finally:
                src_conn.close()

        # 2. Load every AssertionRecord + TaxonAssertion from discovered RunStore bundles
        for rdir in run_dirs:
            rec_path = rdir / "records.jsonl"
            mf_path = rdir / "manifest.json"
            run_id = rdir.name
            if mf_path.exists():
                try:
                    run_id = str(json.loads(mf_path.read_text(encoding="utf-8")).get("run_id") or rdir.name)
                except json.JSONDecodeError:
                    pass
            rec_rows: list[tuple[Any, ...]] = []
            tax_rows: list[tuple[Any, ...]] = []
            for line in rec_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = AssertionRecord.model_validate_json(line)
                rec_rows.append(
                    (
                        rec.record_id,
                        run_id,
                        rec.source,
                        rec.source_record_id,
                        rec.record_type,
                        rec.title,
                        rec.source_url,
                        len(rec.taxa),
                        rec.provenance.raw_path,
                        rec.provenance.raw_sha256,
                        rec.provenance.retrieved_at.isoformat(),
                        rec.provenance.connector_version,
                        rec.provenance.license_note,
                        json.dumps(rec.attributes, sort_keys=True),
                    )
                )
                for idx, tax in enumerate(rec.taxa):
                    t_row_id = hashlib.sha256(
                        f"{rec.record_id}:{idx}:{tax.source}:{tax.scientific_name}".encode()
                    ).hexdigest()[:24]
                    tax_rows.append(
                        (
                            t_row_id,
                            run_id,
                            rec.record_id,
                            rec.source,
                            tax.source,
                            tax.scientific_name,
                            tax.source_taxon_id,
                            tax.rank,
                            tax.status,
                            tax.match_type,
                            tax.confidence,
                            tax.ncbi_taxon_id,
                            tax.gbif_usage_key,
                            tax.gbif_checklist_key,
                            rec.provenance.raw_sha256,
                        )
                    )
            with dest_wh.conn:
                if rec_rows:
                    dest_wh.conn.executemany(
                        """
                        INSERT OR IGNORE INTO assertion_records(
                            record_id, run_id, source, source_record_id, record_type, title,
                            source_url, taxa_count, raw_path, raw_sha256, retrieved_at,
                            connector_version, license_note, attributes_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        rec_rows,
                    )
                if tax_rows:
                    dest_wh.conn.executemany(
                        """
                        INSERT OR IGNORE INTO taxon_assertions(
                            taxon_row_id, run_id, record_id, record_source, taxon_source,
                            scientific_name, source_taxon_id, rank, status, match_type,
                            confidence, ncbi_taxon_id, gbif_usage_key, gbif_checklist_key, raw_sha256
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        tax_rows,
                    )

        fk_violations = len(dest_wh.conn.execute("PRAGMA foreign_key_check").fetchall())

        # 3. Export RFC-4180 CSVs per table
        tables_dir = output_dir / "tables"
        tables_dir.mkdir(parents=True, exist_ok=True)
        table_row_counts: dict[str, int] = {}
        table_summaries: list[MigrationTableSummary] = []

        for tbl in ordered_tables:
            col_names = [str(c["name"]) for c in dest_wh.conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
            rows = dest_wh.conn.execute(f'SELECT * FROM "{tbl}"').fetchall()  # noqa: S608
            csv_path = tables_dir / f"{tbl}.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh, lineterminator="\n")
                writer.writerow(col_names)
                for row in rows:
                    writer.writerow(["" if row[c] is None else row[c] for c in col_names])
            table_row_counts[tbl] = len(rows)
            table_summaries.append(
                MigrationTableSummary(
                    table_name=tbl,
                    row_count=len(rows),
                    column_count=len(col_names),
                    csv_path=str(csv_path.relative_to(output_dir)),
                )
            )

        # 4. PostgreSQL 16+ / pgvector DDL & ordered \copy load scripts
        pg_schema_str: str | None = None
        pg_copy_str: str | None = None
        if dialect in {"all", "postgres"}:
            pg_schema_path = output_dir / "postgres_pgvector_schema.sql"
            pg_copy_path = output_dir / "postgres_copy_load.sql"
            pg_schema_path.write_text(
                _build_postgres_ddl(dest_wh.conn, ordered_tables, embedding_dim=embedding_dim),
                encoding="utf-8",
            )
            pg_copy_path.write_text(
                _build_postgres_copy_sql(ordered_tables, table_row_counts),
                encoding="utf-8",
            )
            pg_schema_str = str(pg_schema_path)
            pg_copy_str = str(pg_copy_path)

        dest_wh.write_variables_manifest()

    # 5. Optional DuckDB & Parquet export
    duck_str: str | None = None
    if dialect in {"all", "duckdb"}:
        try:
            import duckdb  # type: ignore[import-not-found]

            duck_path = output_dir / "consolidated.duckdb"
            pq_dir = output_dir / "parquet"
            pq_dir.mkdir(parents=True, exist_ok=True)
            dconn = duckdb.connect(str(duck_path))
            try:
                for ts in table_summaries:
                    if ts.csv_path and ts.row_count > 0:
                        cpath = output_dir / ts.csv_path
                        dconn.execute(
                            f'CREATE OR REPLACE TABLE "{ts.table_name}" AS SELECT * FROM read_csv_auto(?, header=true)',
                            [str(cpath)],
                        )
                        pq_file = pq_dir / f"{ts.table_name}.parquet"
                        dconn.execute(f'COPY "{ts.table_name}" TO ? (FORMAT PARQUET)', [str(pq_file)])
                        ts.parquet_path = str(pq_file.relative_to(output_dir))
            finally:
                dconn.close()
            duck_str = str(duck_path)
        except ImportError:
            duck_str = None

    var_txt_path, _ = generate_variables_manifest(
        [cons_db_path],
        output_path=output_dir / "variables_schema.txt",
    )

    manifest = MigrationBundleManifest(
        generated_at=utc_now().isoformat(),
        dialect=dialect,
        embedding_dim=embedding_dim,
        input_targets=[str(t) for t in targets],
        sqlite_sources_merged=len(sqlite_sources),
        run_bundles_merged=len(run_dirs),
        consolidated_sqlite=str(cons_db_path),
        postgres_schema_sql=pg_schema_str,
        postgres_copy_sql=pg_copy_str,
        duckdb_path=duck_str,
        variables_manifest_txt=str(var_txt_path),
        foreign_key_violations=fk_violations,
        total_rows=sum(table_row_counts.values()),
        tables=table_summaries,
    )
    (output_dir / "migration_manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return manifest
