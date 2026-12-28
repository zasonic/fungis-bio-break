"""Universal variable, column, and schema dictionary `.txt` generator for data migration.

Automatically inspects every pulled run bundle (`records.jsonl` + `raw/<source>/*`),
downloaded dataset recipe (`fetch`), domain pack (`pack`), FAIR/DuckDB export (`export`),
and 38-table SQLite/Gold warehouse (`PharmaWarehouse`) to emit a deterministic,
human- and machine-readable `.txt` variable & column manifest (`variables_schema.txt`
or `<db_stem>_variables.txt`).

This guarantees every database pulled by Fungi's Bio Break ships with a complete
inventory of table names, column names, nested JSON/XML variable paths, inferred SQL
and Python types, nullability/coverage statistics, primary/foreign keys, and target
consolidation mappings.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fungis_bio_break import __version__
from fungis_bio_break.models import AssertionRecord, RunManifest, utc_now

VARIABLES_MANIFEST_HEADER = "=== FUNGI'S BIO BREAK — DATABASE VARIABLE & COLUMN MIGRATION MANIFEST ==="
DEFAULT_MANIFEST_FILENAME = "variables_schema.txt"

BRONZE_WAREHOUSE_TABLES = frozenset({"schema_migrations", "evidence_sources", "audit_events"})
GOLD_WAREHOUSE_TABLES = frozenset(
    {
        "outcome_classifications",
        "failure_reasons",
        "study_similarity_scores",
        "prediction_records",
        "expert_assessments",
        "validation_results",
        "confidence_history",
        "research_reports",
        "data_quality_findings",
    }
)

CANONICAL_ENVELOPE_COLUMNS: list[tuple[str, str, str, str, str]] = [
    ("record_id", "TEXT / str", "NOT NULL", "PRIMARY KEY", "evidence_sources.source_record_key"),
    ("source", "TEXT / str", "NOT NULL", "INDEX / PARTITION KEY", "evidence_sources.source_name"),
    ("source_record_id", "TEXT / str", "NOT NULL", "NATURAL KEY (with source)", "evidence_sources.external_id"),
    ("record_type", "TEXT / str", "NOT NULL", "DISCRIMINATOR", "records.record_type"),
    ("title", "TEXT / str", "NULLABLE", "", "clinical_trials.title | publications.title"),
    ("source_url", "TEXT / str", "NULLABLE", "", "evidence_sources.source_url"),
    ("taxa", "JSON ARRAY[TaxonAssertion]", "NOT NULL (default [])", "1:N -> taxa.record_id", "taxa.*"),
    ("attributes", "JSON OBJECT", "NOT NULL (default {})", "UNPACKED PER SOURCE BELOW", "silver/gold domain tables"),
    ("provenance.source", "TEXT / str", "NOT NULL", "", "evidence_sources.source_name"),
    ("provenance.source_homepage", "TEXT / str", "NOT NULL", "", "evidence_sources.source_homepage"),
    ("provenance.request_url", "TEXT / str", "NOT NULL", "", "evidence_sources.request_url"),
    (
        "provenance.retrieved_at",
        "TIMESTAMP / ISO-8601",
        "NOT NULL",
        "INGESTION CUTOFF",
        "evidence_sources.ingestion_date",
    ),
    ("provenance.raw_path", "TEXT / str", "NULLABLE", "BRONZE POINTER", "evidence_sources.raw_path"),
    ("provenance.raw_sha256", "CHAR(64) / hex", "NULLABLE", "CONTENT CHECKSUM", "evidence_sources.checksum_sha256"),
    ("provenance.connector_version", "TEXT / str", "NOT NULL", "", "evidence_sources.connector_version"),
    ("provenance.license_note", "TEXT / str", "NOT NULL", "RIGHTS GATE", "evidence_sources.license_note"),
]

TABULAR_TAXA_COLUMNS: list[tuple[str, str, str, str, str]] = [
    ("run_id", "TEXT / str", "NOT NULL", "RUN PARTITION", "runs.run_id"),
    ("record_id", "TEXT / str", "NOT NULL", "FK -> records.record_id", "taxa.record_id"),
    ("record_source", "TEXT / str", "NOT NULL", "", "taxa.record_source"),
    ("taxon_source", "TEXT / str", "NOT NULL", "", "taxa.taxon_source"),
    ("scientific_name", "TEXT / str", "NOT NULL", "INDEX", "microbial_origins.scientific_name"),
    ("source_taxon_id", "TEXT / str", "NULLABLE", "", "taxa.source_taxon_id"),
    ("rank", "TEXT / str", "NULLABLE", "", "taxa.rank"),
    ("status", "TEXT / str", "NULLABLE", "", "taxa.taxonomic_status"),
    ("match_type", "TEXT / str", "NULLABLE", "", "taxa.match_type"),
    ("confidence", "DOUBLE / float", "NULLABLE", "", "taxa.confidence"),
    ("ncbi_taxon_id", "BIGINT / int", "NULLABLE", "EXTERNAL TAXON KEY", "microbial_origins.ncbi_taxon_id"),
    ("gbif_usage_key", "TEXT / str", "NULLABLE", "EXTERNAL TAXON KEY", "microbial_origins.gbif_usage_key"),
    ("gbif_checklist_key", "TEXT / str", "NULLABLE", "", "taxa.gbif_checklist_key"),
    ("raw_sha256", "CHAR(64) / hex", "NULLABLE", "CHECKSUM", "evidence_sources.checksum_sha256"),
]


@dataclass
class VariableStat:
    path: str
    types: set[str] = field(default_factory=set)
    non_null_count: int = 0
    total_seen: int = 0

    def observe(self, value: Any) -> None:
        self.total_seen += 1
        if value is None:
            self.types.add("null")
            return
        self.non_null_count += 1
        if isinstance(value, bool):
            self.types.add("BOOLEAN")
        elif isinstance(value, int):
            self.types.add("INTEGER")
        elif isinstance(value, float):
            self.types.add("DOUBLE")
        elif isinstance(value, str):
            self.types.add("TEXT")
        elif isinstance(value, list):
            self.types.add("ARRAY")
        elif isinstance(value, dict):
            self.types.add("JSON_OBJECT")
        else:
            self.types.add(type(value).__name__.upper())

    @property
    def type_label(self) -> str:
        non_null = sorted(t for t in self.types if t != "null")
        if not non_null:
            return "NULL"
        return " | ".join(non_null)


def _walk_nested_variables(
    payload: Any,
    stats: dict[str, VariableStat],
    *,
    prefix: str = "",
    depth: int = 0,
    max_depth: int = 5,
    max_list_sample: int = 10,
) -> None:
    if depth > max_depth:
        return
    if isinstance(payload, dict):
        for key in sorted(payload.keys(), key=str):
            key_str = str(key)
            path = f"{prefix}.{key_str}" if prefix else key_str
            val = payload[key]
            stat = stats.setdefault(path, VariableStat(path=path))
            stat.observe(val)
            if isinstance(val, dict):
                _walk_nested_variables(
                    val, stats, prefix=path, depth=depth + 1, max_depth=max_depth, max_list_sample=max_list_sample
                )
            elif isinstance(val, list) and val:
                elem_prefix = f"{path}[]"
                for item in val[:max_list_sample]:
                    if isinstance(item, (dict, list)):
                        _walk_nested_variables(
                            item,
                            stats,
                            prefix=elem_prefix,
                            depth=depth + 1,
                            max_depth=max_depth,
                            max_list_sample=max_list_sample,
                        )
                    else:
                        elem_stat = stats.setdefault(elem_prefix, VariableStat(path=elem_prefix))
                        elem_stat.observe(item)
    elif isinstance(payload, list):
        elem_prefix = f"{prefix}[]" if prefix else "[]"
        for item in payload[:max_list_sample]:
            if isinstance(item, (dict, list)):
                _walk_nested_variables(
                    item,
                    stats,
                    prefix=elem_prefix,
                    depth=depth + 1,
                    max_depth=max_depth,
                    max_list_sample=max_list_sample,
                )
            else:
                elem_stat = stats.setdefault(elem_prefix, VariableStat(path=elem_prefix))
                elem_stat.observe(item)


def _infer_scalar_text_type(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        return "null"
    low = stripped.lower()
    if low in {"true", "false"}:
        return "BOOLEAN"
    try:
        int(stripped)
        return "INTEGER"
    except ValueError:
        pass
    try:
        float(stripped)
        return "DOUBLE"
    except ValueError:
        pass
    return "TEXT"


def _infer_consolidation_target(source: str, variable_path: str) -> str:
    clean = variable_path.removeprefix("attributes.")
    head = clean.split(".", 1)[0].split("[", 1)[0]

    if source in {"clinicaltrials-gov", "aact"}:
        mapping = {
            "nct_id": "clinical_trials.nct_id",
            "brief_title": "clinical_trials.title",
            "official_title": "clinical_trials.title",
            "phase": "clinical_trials.phase",
            "phases": "clinical_trials.phase",
            "study_type": "clinical_trials.study_type",
            "allocation": "clinical_trials.allocation",
            "masking": "clinical_trials.masking",
            "intervention_model": "clinical_trials.study_type",
            "primary_purpose": "clinical_trials.study_type",
            "start_date": "clinical_trials.start_date",
            "first_post_date": "clinical_trials.first_post_date",
            "overall_status": "trial_versions.overall_status",
            "enrollment_count": "trial_versions.enrollment_count",
            "enrollment": "trial_versions.enrollment_count",
            "enrollment_type": "trial_versions.enrollment_type",
            "why_stopped": "trial_versions.why_stopped",
            "has_results": "trial_versions.has_results",
            "last_update_post_date": "trial_versions.public_date",
            "results_first_post_date": "trial_versions.public_date",
            "lead_sponsor": "organizations.canonical_name",
            "conditions": "indications.canonical_name",
            "arms": "trial_arms.*",
            "arm_groups": "trial_arms.*",
            "interventions": "trial_arms.intervention_description",
            "primary_outcomes": "trial_endpoints.*",
            "secondary_outcomes": "trial_endpoints.*",
            "outcome_measures": "clinical_observations.*",
            "outcome_analyses": "clinical_observations.*",
            "eligibility": "patient_population_summaries.*",
        }
        return mapping.get(head, f"trial_versions.snapshot_json -> {clean}")

    if source in {"pubmed", "europe-pmc", "openalex", "crossref"}:
        pub_map = {
            "pmid": "publications.pmid",
            "pmcid": "publications.pmcid",
            "doi": "publications.doi",
            "journal": "publications.journal",
            "pub_date": "publications.pub_date",
            "published_date": "publications.pub_date",
            "publication_year": "publications.pub_date",
            "abstract": "publications.abstract",
            "abstract_sections": "publications.abstract",
            "is_retracted": "publications.is_retracted",
            "referenced_nct_ids": "publications.referenced_nct_ids_json",
        }
        return pub_map.get(head, f"publications.raw_metadata -> {clean}")

    if source in {"openfda", "dailymed", "fda-crl-archive", "fda-orange-book"}:
        reg_map = {
            "application_number": "regulatory_documents.application_number",
            "appl_no": "regulatory_documents.application_number",
            "setid": "regulatory_documents.application_number",
            "sponsor_name": "regulatory_documents.sponsor_name",
            "applicant_full_name": "regulatory_documents.sponsor_name",
            "submission_status": "approval_decisions.decision_type",
            "submission_status_date": "approval_decisions.decision_date",
            "approval_date": "approval_decisions.decision_date",
            "letter_date": "regulatory_documents.public_date",
            "letter_type": "regulatory_documents.doc_type",
            "deficiencies": "regulatory_deficiencies.*",
            "published_date": "regulatory_documents.public_date",
            "reason_for_recall": "regulatory_deficiencies.description",
            "trade_name": "drug_aliases.alias_name",
            "ingredient": "drugs.canonical_name",
            "patent_no": "regulatory_documents.raw_metadata_json -> patents",
            "exclusivity_code": "regulatory_documents.raw_metadata_json -> exclusivities",
        }
        return reg_map.get(head, f"regulatory_documents.raw_metadata_json -> {clean}")

    if source in {"rxnorm", "pubchem", "chembl", "chebi"}:
        chem_map = {
            "rxcui": "drugs.rxcui",
            "chembl_id": "drugs.chembl_id",
            "cid": "drugs.pubchem_cid",
            "chebi_id": "drugs.chebi_id",
            "inchikey": "drugs.inchikey",
            "unii": "drugs.unii",
            "canonical_smiles": "drugs.distinct_formulations_json",
            "synonyms": "drug_aliases.alias_name",
            "brand_names": "drug_aliases.alias_name",
        }
        return chem_map.get(head, f"drugs.attributes -> {clean}")

    if source == "huggingface-hub":
        return f"model_registry / model_versions -> {clean}"

    return f"records.attributes_json -> {clean}"


def _format_table_block(
    table_title: str,
    rows: list[tuple[int, str, str, str, str, str, str]],
    *,
    notes: list[str] | None = None,
) -> list[str]:
    lines = [
        f"# TABLE / ENTITY: {table_title}",
    ]
    if notes:
        for note in notes:
            lines.append(f"#   {note}")
    lines.append(
        "ordinal | variable_or_column | data_type | nullable_or_coverage | key_or_constraint | "
        "upstream_source | consolidation_target"
    )
    lines.append("-" * 132)
    if not rows:
        lines.append("0 | (no columns observed) | NONE | 0/0 | - | - | -")
    else:
        for ordinal, col_name, dtype, cov, constraint, src, target in rows:
            lines.append(f"{ordinal} | {col_name} | {dtype} | {cov} | {constraint or '-'} | {src} | {target}")
    lines.append("")
    return lines


def _extract_xml_paths(xml_bytes: bytes, *, max_elements: int = 500) -> dict[str, VariableStat]:
    stats: dict[str, VariableStat] = {}
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return stats

    visited = 0

    def _strip_ns(tag: str) -> str:
        return tag.split("}", 1)[1] if "}" in tag else tag

    def _walk_el(elem: ET.Element, prefix: str, depth: int) -> None:
        nonlocal visited
        if visited >= max_elements or depth > 7:
            return
        visited += 1
        tag = _strip_ns(elem.tag)
        path = f"{prefix}/{tag}" if prefix else tag
        for attr_k, attr_v in sorted(elem.attrib.items()):
            attr_path = f"{path}[@{_strip_ns(attr_k)}]"
            st = stats.setdefault(attr_path, VariableStat(path=attr_path))
            st.observe(attr_v)
        text = (elem.text or "").strip()
        children = list(elem)
        if text or not children:
            st = stats.setdefault(path, VariableStat(path=path))
            st.observe(text if text else None)
        for child in children:
            _walk_el(child, path, depth + 1)

    _walk_el(root, "", 0)
    return stats


def _inspect_tabular_stream(
    text_stream: io.TextIOBase,
    *,
    source_label: str,
    table_label: str,
    preferred_delimiter: str | None = None,
    max_sample_rows: int = 50,
) -> list[str]:
    sample_lines: list[str] = []
    for _ in range(max_sample_rows + 5):
        line = text_stream.readline()
        if not line:
            break
        if line.startswith("#") and not sample_lines:
            continue
        if line.strip():
            sample_lines.append(line)
    if not sample_lines:
        return _format_table_block(table_label, [], notes=[f"source={source_label}", "empty tabular stream"])

    header_line = sample_lines[0]
    if preferred_delimiter:
        delimiter = preferred_delimiter
    else:
        counts = {d: header_line.count(d) for d in ("|", "\t", "~", ",", ";")}
        best_delim, best_count = max(counts.items(), key=lambda kv: kv[1])
        delimiter = best_delim if best_count > 0 else ","

    reader = csv.reader(sample_lines, delimiter=delimiter)
    try:
        headers = [h.strip() for h in next(reader)]
    except StopIteration:
        return _format_table_block(table_label, [], notes=[f"source={source_label}"])

    col_stats = [VariableStat(path=h or f"column_{idx + 1}") for idx, h in enumerate(headers)]
    sampled = 0
    for row in reader:
        sampled += 1
        for idx, stat in enumerate(col_stats):
            cell = row[idx].strip() if idx < len(row) else ""
            if not cell:
                stat.observe(None)
            else:
                inferred = _infer_scalar_text_type(cell)
                stat.total_seen += 1
                stat.non_null_count += 1
                stat.types.add(inferred)

    delim_name = {
        "|": "pipe ('|')",
        "\t": "tab ('\\t')",
        "~": "tilde ('~')",
        ",": "comma (',')",
        ";": "semicolon (';')",
    }.get(delimiter, repr(delimiter))
    table_rows: list[tuple[int, str, str, str, str, str, str]] = []
    for idx, stat in enumerate(col_stats, start=1):
        cov = f"{stat.non_null_count}/{sampled} sampled" if sampled else "header_only"
        key_hint = "CANDIDATE KEY / ID" if stat.path.lower().endswith(("_id", "id", "nct_id", "key")) else "-"
        target = _infer_consolidation_target(source_label, stat.path)
        table_rows.append((idx, stat.path, stat.type_label if sampled else "TEXT", cov, key_hint, source_label, target))

    return _format_table_block(
        table_label,
        table_rows,
        notes=[
            f"delimiter={delim_name} | column_count={len(headers)} | sampled_data_rows={sampled}",
        ],
    )


def _inspect_obo_text(text: str, *, source_label: str, table_label: str) -> list[str]:
    stats: dict[str, VariableStat] = {}
    stanza = "Header"
    for line in text.splitlines()[:2000]:
        stripped = line.strip()
        if not stripped or stripped.startswith("!"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            stanza = stripped[1:-1]
            continue
        if ":" in stripped:
            key, val = stripped.split(":", 1)
            path = f"{stanza}.{key.strip()}"
            st = stats.setdefault(path, VariableStat(path=path))
            st.observe(val.strip())
    rows = [
        (
            idx,
            st.path,
            st.type_label,
            f"{st.non_null_count} occurrences",
            "PRIMARY TERM ID" if st.path == "Term.id" else "-",
            source_label,
            f"ontology_terms.{st.path.split('.', 1)[-1]}",
        )
        for idx, st in enumerate(sorted(stats.values(), key=lambda s: s.path), start=1)
    ]
    return _format_table_block(table_label, rows, notes=["format=OBO Ontology Flatfile"])


def _inspect_arbitrary_file(file_path: Path, *, source_label: str) -> list[str]:
    name_lower = file_path.name.lower()
    lines: list[str] = []

    if name_lower.endswith((".sqlite", ".sqlite3", ".db")):
        return _build_sqlite_manifest_lines(file_path)

    if name_lower.endswith(".duckdb"):
        try:
            import duckdb  # type: ignore[import-not-found]

            con = duckdb.connect(str(file_path), read_only=True)
            try:
                tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
                for tbl in sorted(tables):
                    desc = con.execute(f"DESCRIBE {tbl}").fetchall()  # noqa: S608
                    cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]  # noqa: S608
                    t_rows = [
                        (
                            i,
                            str(col[0]),
                            str(col[1]),
                            "NULLABLE" if str(col[2]).upper() == "YES" else "NOT NULL",
                            str(col[3] or "-"),
                            source_label,
                            f"{tbl}.{col[0]}",
                        )
                        for i, col in enumerate(desc, start=1)
                    ]
                    lines.extend(
                        _format_table_block(f"{file_path.name} :: {tbl}", t_rows, notes=[f"duckdb_rows={cnt}"])
                    )
                return lines
            finally:
                con.close()
        except Exception as exc:
            return _format_table_block(
                file_path.name,
                [(1, "(duckdb_introspection_unavailable)", "BINARY", "-", str(exc), source_label, "-")],
            )

    if zipfile.is_zipfile(file_path):
        with zipfile.ZipFile(file_path, "r") as zf:
            members = sorted(info.filename for info in zf.infolist() if not info.is_dir())
            lines.append(f"# ZIP ARCHIVE: {file_path.name} ({len(members)} member files)")
            lines.append("")
            for member in members[:60]:
                m_low = member.lower()
                with zf.open(member, "r") as raw_member:
                    head_bytes = raw_member.read(262144)
                if m_low.endswith((".csv", ".tsv", ".tab", ".txt")):
                    pref = "\t" if m_low.endswith((".tsv", ".tab")) else ("|" if m_low.endswith(".txt") else ",")
                    lines.extend(
                        _inspect_tabular_stream(
                            io.StringIO(head_bytes.decode("utf-8", errors="replace")),
                            source_label=source_label,
                            table_label=f"{file_path.name}::{member}",
                            preferred_delimiter=pref if m_low.endswith((".tsv", ".tab")) else None,
                        )
                    )
                elif m_low.endswith((".xml", ".eml")):
                    xml_stats = _extract_xml_paths(head_bytes)
                    rows = [
                        (i, s.path, s.type_label, f"{s.non_null_count}/{s.total_seen}", "-", source_label, s.path)
                        for i, s in enumerate(sorted(xml_stats.values(), key=lambda x: x.path), start=1)
                    ]
                    lines.extend(_format_table_block(f"{file_path.name}::{member}", rows, notes=["format=XML"]))
                elif m_low.endswith((".json", ".jsonl")):
                    j_stats: dict[str, VariableStat] = {}
                    text = head_bytes.decode("utf-8", errors="replace")
                    try:
                        if m_low.endswith(".jsonl"):
                            for ln in text.splitlines()[:40]:
                                if ln.strip():
                                    _walk_nested_variables(json.loads(ln), j_stats)
                        else:
                            _walk_nested_variables(json.loads(text), j_stats)
                    except json.JSONDecodeError:
                        pass
                    rows = [
                        (i, s.path, s.type_label, f"{s.non_null_count}/{s.total_seen}", "-", source_label, s.path)
                        for i, s in enumerate(sorted(j_stats.values(), key=lambda x: x.path), start=1)
                    ]
                    lines.extend(_format_table_block(f"{file_path.name}::{member}", rows, notes=["format=JSON"]))
                else:
                    b_row = (1, Path(member).name, "BINARY_MEMBER", f"{len(head_bytes)}+ bytes", "-", source_label, "-")
                    lines.extend(_format_table_block(f"{file_path.name}::{member}", [b_row]))
        return lines

    open_fn = gzip.open if name_lower.endswith(".gz") else open
    inner_name = name_lower[:-3] if name_lower.endswith(".gz") else name_lower

    try:
        with open_fn(file_path, "rb") as fh:
            sample_bytes = fh.read(524288)
    except OSError as exc:
        return _format_table_block(file_path.name, [(1, "unreadable_file", "ERROR", "-", str(exc), source_label, "-")])

    text_sample = sample_bytes.decode("utf-8", errors="replace")

    if inner_name.endswith(".obo") or text_sample.lstrip().startswith("format-version:"):
        return _inspect_obo_text(text_sample, source_label=source_label, table_label=file_path.name)

    if inner_name.endswith((".xml", ".eml")) or text_sample.lstrip().startswith("<?xml"):
        xml_stats = _extract_xml_paths(sample_bytes)
        rows = [
            (i, s.path, s.type_label, f"{s.non_null_count}/{s.total_seen}", "-", source_label, s.path)
            for i, s in enumerate(sorted(xml_stats.values(), key=lambda x: x.path), start=1)
        ]
        return _format_table_block(file_path.name, rows, notes=["format=XML"])

    if inner_name.endswith((".jsonl", ".ndjson")):
        j_stats = {}
        row_cnt = 0
        for ln in text_sample.splitlines()[:60]:
            if ln.strip():
                try:
                    _walk_nested_variables(json.loads(ln), j_stats)
                    row_cnt += 1
                except json.JSONDecodeError:
                    break
        rows = [
            (
                i,
                s.path,
                s.type_label,
                f"{s.non_null_count}/{row_cnt} sampled",
                "PRIMARY KEY" if s.path in {"record_id", "drug_id", "clinical_trial_id", "prediction_id"} else "-",
                source_label,
                _infer_consolidation_target(source_label, s.path),
            )
            for i, s in enumerate(sorted(j_stats.values(), key=lambda x: x.path), start=1)
        ]
        return _format_table_block(file_path.name, rows, notes=[f"format=JSONL | sampled_rows={row_cnt}"])

    if inner_name.endswith(".json") or text_sample.lstrip().startswith(("{", "[")):
        j_stats = {}
        try:
            _walk_nested_variables(json.loads(text_sample), j_stats)
            rows = [
                (i, s.path, s.type_label, f"{s.non_null_count}/{s.total_seen}", "-", source_label, s.path)
                for i, s in enumerate(sorted(j_stats.values(), key=lambda x: x.path), start=1)
            ]
            return _format_table_block(file_path.name, rows, notes=["format=JSON"])
        except json.JSONDecodeError:
            pass

    if inner_name.endswith((".csv", ".tsv", ".tab", ".txt", ".sssom.tsv")):
        pref = "\t" if inner_name.endswith((".tsv", ".tab")) else ("," if inner_name.endswith(".csv") else None)
        return _inspect_tabular_stream(
            io.StringIO(text_sample),
            source_label=source_label,
            table_label=file_path.name,
            preferred_delimiter=pref,
        )

    if inner_name.endswith((".fa", ".fasta", ".fna", ".faa")) or text_sample.startswith(">"):
        return _format_table_block(
            file_path.name,
            [
                (1, "fasta_header_id", "TEXT", "NOT NULL", "SEQUENCE ID", source_label, "sequences.sequence_id"),
                (2, "fasta_description", "TEXT", "NULLABLE", "-", source_label, "sequences.description"),
                (3, "sequence_residues", "TEXT", "NOT NULL", "-", source_label, "sequences.residues"),
            ],
            notes=["format=FASTA biological sequence flatfile"],
        )

    bin_row = (1, file_path.name, "BINARY_PAYLOAD", f"{file_path.stat().st_size} bytes", "SHA-256", source_label, "-")
    return _format_table_block(
        file_path.name,
        [bin_row],
        notes=["binary or opaque release artifact"],
    )


def write_run_variables_manifest(
    run_dir: Path,
    *,
    manifest: RunManifest | None = None,
    records: list[AssertionRecord] | None = None,
    output_path: Path | None = None,
) -> Path:
    """Write `variables_schema.txt` cataloging envelope, per-source attributes, and raw fields."""

    if manifest is None and (run_dir / "manifest.json").exists():
        manifest = RunManifest.model_validate_json((run_dir / "manifest.json").read_text(encoding="utf-8"))
    if records is None:
        rec_path = run_dir / "records.jsonl"
        records = (
            [
                AssertionRecord.model_validate_json(line)
                for line in rec_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            if rec_path.exists()
            else []
        )

    sources_seen = sorted(
        {rec.source for rec in records}
        | ({st.source for st in manifest.statuses} if manifest is not None else set())
    )
    lines: list[str] = [
        VARIABLES_MANIFEST_HEADER,
        "manifest_kind: run_bundle",
        f"tool_version: {__version__}",
        f"generated_at: {utc_now().isoformat()}",
        f"run_id: {manifest.run_id if manifest else run_dir.name}",
        f"command: {manifest.command if manifest else 'offline_inspection'}",
        f"target_directory: {run_dir}",
        f"record_count: {len(records)}",
        f"upstream_databases: {', '.join(sources_seen) if sources_seen else 'none'}",
        "",
        "[SECTION 1 — CANONICAL ASSERTION ENVELOPE & TABULAR EXPORT COLUMNS]",
        "",
    ]

    env_rows = [
        (idx, col, dtype, nullable, key_role, "fungis-bio-break", target)
        for idx, (col, dtype, nullable, key_role, target) in enumerate(CANONICAL_ENVELOPE_COLUMNS, start=1)
    ]
    lines.extend(
        _format_table_block(
            "records.jsonl / records.csv (AssertionRecord Envelope)",
            env_rows,
            notes=[f"total_records={len(records)}"],
        )
    )

    taxa_total = sum(len(r.taxa) for r in records)
    taxa_rows = [
        (idx, col, dtype, nullable, key_role, "fungis-bio-break", target)
        for idx, (col, dtype, nullable, key_role, target) in enumerate(TABULAR_TAXA_COLUMNS, start=1)
    ]
    lines.extend(
        _format_table_block(
            "taxa.csv (Normalized TaxonAssertion Rows)",
            taxa_rows,
            notes=[f"total_taxa_assertions={taxa_total}"],
        )
    )

    lines.append("[SECTION 2 — PULLED PER-DATABASE ATTRIBUTE VARIABLES (records.jsonl -> attributes.*)]")
    lines.append("")
    by_source: dict[str, list[AssertionRecord]] = defaultdict(list)
    for rec in records:
        by_source[rec.source].append(rec)

    if not by_source:
        lines.append("# No records emitted in this run; see statuses.json for per-source status.")
        lines.append("")
    else:
        for src in sorted(by_source):
            src_recs = by_source[src]
            attr_stats: dict[str, VariableStat] = {}
            for rec in src_recs:
                _walk_nested_variables(rec.attributes, attr_stats, prefix="attributes")
            rows = [
                (
                    idx,
                    st.path,
                    st.type_label,
                    f"{st.non_null_count}/{len(src_recs)} records",
                    "-",
                    src,
                    _infer_consolidation_target(src, st.path),
                )
                for idx, st in enumerate(sorted(attr_stats.values(), key=lambda s: s.path), start=1)
            ]
            lines.extend(
                _format_table_block(
                    f"{src} :: Normalized Attributes",
                    rows,
                    notes=[f"source_records={len(src_recs)} | observed_variables={len(rows)}"],
                )
            )

    lines.append("[SECTION 3 — RAW UPSTREAM PAYLOAD VARIABLES (raw/<source>/*)]")
    lines.append("")
    raw_dir = run_dir / "raw"
    if raw_dir.exists():
        raw_by_source: dict[str, list[Path]] = defaultdict(list)
        for p in sorted(raw_dir.rglob("*")):
            if p.is_file():
                rel_parts = p.relative_to(raw_dir).parts
                src_label = rel_parts[0] if len(rel_parts) > 1 else "raw"
                raw_by_source[src_label].append(p)
        for src_label in sorted(raw_by_source):
            files_list = raw_by_source[src_label]
            raw_stats: dict[str, VariableStat] = {}
            formats_seen: set[str] = set()
            for fpath in files_list[:20]:
                raw_bytes = fpath.read_bytes()
                if fpath.suffix.lower() == ".xml" or raw_bytes.lstrip().startswith(b"<"):
                    formats_seen.add("XML")
                    for k, v in _extract_xml_paths(raw_bytes).items():
                        existing = raw_stats.setdefault(k, VariableStat(path=k))
                        existing.types |= v.types
                        existing.non_null_count += v.non_null_count
                        existing.total_seen += v.total_seen
                else:
                    formats_seen.add("JSON")
                    try:
                        payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
                        _walk_nested_variables(payload, raw_stats, prefix="raw", max_depth=4, max_list_sample=5)
                    except json.JSONDecodeError:
                        pass
            raw_rows = [
                (
                    idx,
                    st.path,
                    st.type_label,
                    f"{st.non_null_count} non-null",
                    "BRONZE RAW FIELD",
                    src_label,
                    _infer_consolidation_target(src_label, st.path.removeprefix("raw.")),
                )
                for idx, st in enumerate(sorted(raw_stats.values(), key=lambda s: s.path), start=1)
            ]
            fmt_list = ",".join(sorted(formats_seen)) or "none"
            lines.extend(
                _format_table_block(
                    f"{src_label} :: Bronze Raw Response Schema",
                    raw_rows,
                    notes=[f"raw_snapshot_files={len(files_list)} | payload_formats={fmt_list}"],
                )
            )

    dest = output_path or (run_dir / DEFAULT_MANIFEST_FILENAME)
    dest.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dest


def write_fetch_variables_manifest(
    fetch_dir: Path,
    *,
    manifest: Any | None = None,
    output_path: Path | None = None,
) -> Path:
    """Write `variables_schema.txt` next to a downloaded dataset artifact (`fbb fetch run`)."""

    if manifest is None and (fetch_dir / "fetch-manifest.json").exists():
        from fungis_bio_break.fetch import FetchManifest

        manifest = FetchManifest.model_validate_json((fetch_dir / "fetch-manifest.json").read_text(encoding="utf-8"))

    recipe_id = getattr(manifest, "recipe_id", fetch_dir.parent.name)
    source_id = getattr(manifest, "source_id", recipe_id)
    local_file = getattr(manifest, "local_file", None)
    payload_path = (fetch_dir / local_file) if local_file else next(
        (
            p
            for p in sorted(fetch_dir.iterdir())
            if p.is_file() and p.name not in {"fetch-manifest.json", DEFAULT_MANIFEST_FILENAME}
        ),
        None,
    )

    lines: list[str] = [
        VARIABLES_MANIFEST_HEADER,
        "manifest_kind: fetched_dataset",
        f"tool_version: {__version__}",
        f"generated_at: {utc_now().isoformat()}",
        f"recipe_id: {recipe_id}",
        f"source_id: {source_id}",
        f"version: {getattr(manifest, 'version', fetch_dir.name)}",
        f"local_file: {payload_path.name if payload_path else 'missing'}",
        f"sha256: {getattr(manifest, 'sha256', 'unknown')}",
        f"license: {getattr(manifest, 'license', 'unknown')}",
        "",
        "[EXTRACTED DATASET TABLES, COLUMNS, AND VARIABLES]",
        "",
    ]
    if payload_path and payload_path.exists():
        lines.extend(_inspect_arbitrary_file(payload_path, source_label=source_id))
    else:
        lines.append("# Payload file not present on disk.")

    dest = output_path or (fetch_dir / DEFAULT_MANIFEST_FILENAME)
    dest.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dest


def write_pack_variables_manifest(
    pack_dir: Path,
    *,
    manifest: Any | None = None,
    output_path: Path | None = None,
) -> Path:
    """Write a unified `variables_schema.txt` across a Domain Pack's resolve, collect, and SSSOM outputs."""

    if manifest is None and (pack_dir / "pack-manifest.json").exists():
        from fungis_bio_break.packs import PackRunManifest

        manifest = PackRunManifest.model_validate_json((pack_dir / "pack-manifest.json").read_text(encoding="utf-8"))

    lines: list[str] = [
        VARIABLES_MANIFEST_HEADER,
        "manifest_kind: domain_pack_bundle",
        f"tool_version: {__version__}",
        f"generated_at: {utc_now().isoformat()}",
        f"pack_id: {getattr(manifest, 'pack_id', pack_dir.name)}",
        f"taxon_name: {getattr(manifest, 'taxon_name', 'unknown')}",
        f"target_directory: {pack_dir}",
        "",
        "[PACK SUB-BUNDLES & CROSSWALK TABLES]",
        "",
    ]
    if manifest is not None:
        res_dir = pack_dir / manifest.resolve_run_dir
        col_dir = pack_dir / manifest.collect_run_dir
        cw_path = pack_dir / manifest.crosswalk_sssom_path
        if cw_path.exists():
            lines.extend(_inspect_arbitrary_file(cw_path, source_label="sssom-crosswalk"))
        for label, sub_dir in (("RESOLVE RUN", res_dir), ("COLLECT RUN", col_dir)):
            sub_manifest_txt = sub_dir / DEFAULT_MANIFEST_FILENAME
            if not sub_manifest_txt.exists() and (sub_dir / "manifest.json").exists():
                write_run_variables_manifest(sub_dir)
            if sub_manifest_txt.exists():
                lines.append(f"=== INCLUDED {label} ({sub_dir.relative_to(pack_dir)}) ===")
                lines.extend(sub_manifest_txt.read_text(encoding="utf-8").splitlines()[1:])
                lines.append("")

    dest = output_path or (pack_dir / DEFAULT_MANIFEST_FILENAME)
    dest.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dest


def write_export_variables_manifest(
    export_dir: Path,
    *,
    run_dir: Path | None = None,
    output_path: Path | None = None,
) -> Path:
    """Write `variables_schema.txt` cataloging tabular CSV, Frictionless, RO-Crate, Parquet, and DuckDB views."""

    lines: list[str] = [
        VARIABLES_MANIFEST_HEADER,
        "manifest_kind: fair_and_tabular_export",
        f"tool_version: {__version__}",
        f"generated_at: {utc_now().isoformat()}",
        f"export_directory: {export_dir}",
        f"source_run_directory: {run_dir or export_dir}",
        "",
        "[EXPORTED RELATIONAL / TABULAR VIEWS]",
        "",
    ]
    for candidate in ("records.csv", "taxa.csv", "datapackage.json", "ro-crate-metadata.json", "run.duckdb"):
        cpath = export_dir / candidate
        if cpath.exists():
            lines.extend(_inspect_arbitrary_file(cpath, source_label="fbb-export"))

    src_dir = run_dir or export_dir
    if (src_dir / "records.jsonl").exists():
        recs = [
            AssertionRecord.model_validate_json(ln)
            for ln in (src_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        by_source: dict[str, dict[str, VariableStat]] = defaultdict(dict)
        counts: dict[str, int] = defaultdict(int)
        for rec in recs:
            counts[rec.source] += 1
            _walk_nested_variables(rec.attributes, by_source[rec.source], prefix="attributes")
        if by_source:
            lines.append("[UNPACKED JSON ATTRIBUTE VARIABLES INSIDE records.csv -> attributes_json]")
            lines.append("")
            for src in sorted(by_source):
                rows = [
                    (
                        idx,
                        st.path,
                        st.type_label,
                        f"{st.non_null_count}/{counts[src]} rows",
                        "-",
                        src,
                        _infer_consolidation_target(src, st.path),
                    )
                    for idx, st in enumerate(sorted(by_source[src].values(), key=lambda s: s.path), start=1)
                ]
                lines.extend(_format_table_block(f"{src} :: attributes_json nested variables", rows))

    dest = output_path or (export_dir / DEFAULT_MANIFEST_FILENAME)
    dest.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dest


def _classify_warehouse_layer(table_name: str, sql_ddl: str) -> str:
    if "USING fts5" in sql_ddl.lower():
        return "Search / Virtual FTS5"
    if table_name in BRONZE_WAREHOUSE_TABLES:
        return "Bronze / Provenance & Control"
    if table_name in GOLD_WAREHOUSE_TABLES:
        return "Gold / Analytical & Forecasting"
    return "Silver / Standardized Clinical & Regulatory"


def _build_sqlite_manifest_lines(db_path: Path, *, conn: sqlite3.Connection | None = None) -> list[str]:
    owns_conn = conn is None
    connection = conn or sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    try:
        master_rows = connection.execute(
            """
            SELECT name, type, COALESCE(sql, '') AS sql
            FROM sqlite_master
            WHERE type IN ('table', 'view')
              AND name NOT LIKE 'sqlite_%'
              AND name NOT LIKE 'fts_evidence_%'
            ORDER BY name
            """
        ).fetchall()

        total_rows_across_db = 0
        table_blocks: list[str] = []
        json_unpack_blocks: list[str] = []

        for mrow in master_rows:
            tbl = str(mrow["name"])
            ddl = str(mrow["sql"])
            layer = _classify_warehouse_layer(tbl, ddl)
            try:
                cnt_row = connection.execute(f'SELECT COUNT(*) AS cnt FROM "{tbl}"').fetchone()  # noqa: S608
                row_count = int(cnt_row["cnt"]) if cnt_row else 0
            except sqlite3.Error:
                row_count = 0
            total_rows_across_db += row_count

            fk_map: dict[str, str] = {}
            try:
                for fk in connection.execute(f'PRAGMA foreign_key_list("{tbl}")').fetchall():
                    fk_map[str(fk["from"])] = f"FK -> {fk['table']}({fk['to']})"
            except sqlite3.Error:
                pass

            col_info = connection.execute(f'PRAGMA table_info("{tbl}")').fetchall()
            rows: list[tuple[int, str, str, str, str, str, str]] = []
            json_cols: list[str] = []
            for idx, col in enumerate(col_info, start=1):
                cname = str(col["name"])
                ctype = str(col["type"] or "TEXT (FTS5)")
                notnull = "NOT NULL" if int(col["notnull"]) else "NULLABLE"
                pk_pos = int(col["pk"])
                constraints: list[str] = []
                if pk_pos > 0:
                    constraints.append("PRIMARY KEY" if pk_pos == 1 else f"PRIMARY KEY ({pk_pos})")
                if cname in fk_map:
                    constraints.append(fk_map[cname])
                if col["dflt_value"] is not None:
                    constraints.append(f"DEFAULT {col['dflt_value']}")
                rows.append(
                    (
                        idx,
                        cname,
                        ctype,
                        notnull,
                        "; ".join(constraints) if constraints else "-",
                        "sqlite_warehouse",
                        f"{tbl}.{cname}",
                    )
                )
                if cname.endswith("_json") and row_count > 0:
                    json_cols.append(cname)

            table_blocks.extend(
                _format_table_block(
                    tbl,
                    rows,
                    notes=[f"layer={layer} | row_count={row_count} | column_count={len(rows)}"],
                )
            )

            for jcol in json_cols:
                try:
                    sample_rows = connection.execute(
                        f'SELECT "{jcol}" AS val FROM "{tbl}" WHERE "{jcol}" IS NOT NULL LIMIT 25'  # noqa: S608
                    ).fetchall()
                except sqlite3.Error:
                    continue
                jstats: dict[str, VariableStat] = {}
                parsed = 0
                for srow in sample_rows:
                    raw_val = srow["val"]
                    if not isinstance(raw_val, str) or not raw_val.strip():
                        continue
                    try:
                        _walk_nested_variables(json.loads(raw_val), jstats, prefix=f"{tbl}.{jcol}")
                        parsed += 1
                    except json.JSONDecodeError:
                        continue
                if jstats:
                    j_rows = [
                        (
                            i,
                            st.path,
                            st.type_label,
                            f"{st.non_null_count}/{parsed} sampled",
                            "JSON SUBFIELD",
                            tbl,
                            st.path,
                        )
                        for i, st in enumerate(sorted(jstats.values(), key=lambda s: s.path), start=1)
                    ]
                    json_unpack_blocks.extend(
                        _format_table_block(
                            f"{tbl}.{jcol} (Unpacked Nested JSON Variables)",
                            j_rows,
                            notes=[f"sampled_non_null_rows={parsed}"],
                        )
                    )

        header = [
            VARIABLES_MANIFEST_HEADER,
            "manifest_kind: sqlite_relational_warehouse",
            f"tool_version: {__version__}",
            f"generated_at: {utc_now().isoformat()}",
            f"database_path: {db_path}",
            f"table_count: {len(master_rows)}",
            f"total_rows_across_tables: {total_rows_across_db}",
            "",
            "[SECTION 1 — RELATIONAL TABLE & COLUMN DEFINITIONS]",
            "",
            *table_blocks,
        ]
        if json_unpack_blocks:
            header.extend(
                [
                    "[SECTION 2 — UNPACKED JSON PAYLOAD VARIABLES FOR COLUMNAR MIGRATION]",
                    "",
                    *json_unpack_blocks,
                ]
            )
        return header
    finally:
        if owns_conn:
            connection.close()


def write_sqlite_variables_manifest(
    db_path: Path,
    *,
    conn: sqlite3.Connection | None = None,
    output_path: Path | None = None,
) -> Path | None:
    """Write `<db_stem>_variables.txt` alongside a SQLite database (skips `:memory:` unless output_path given)."""

    if str(db_path) == ":memory:" and output_path is None:
        return None
    dest = output_path or db_path.with_name(f"{db_path.stem}_variables.txt")
    dest.parent.mkdir(parents=True, exist_ok=True)
    lines = _build_sqlite_manifest_lines(db_path, conn=conn)
    dest.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dest


def write_gold_export_variables_manifest(
    output_dir: Path,
    *,
    db_path: Path | None = None,
    output_path: Path | None = None,
) -> Path:
    """Write `variables_schema.txt` for Gold analytical JSONL/Parquet/DuckDB exports."""

    lines: list[str] = [
        VARIABLES_MANIFEST_HEADER,
        "manifest_kind: pharma_gold_analytical_export",
        f"tool_version: {__version__}",
        f"generated_at: {utc_now().isoformat()}",
        f"export_directory: {output_dir}",
        f"source_warehouse: {db_path or 'unknown'}",
        "",
        "[GOLD ANALYTICAL DATASETS & COLUMNS]",
        "",
    ]
    for fpath in sorted(output_dir.iterdir()):
        if fpath.is_file() and (
            fpath.name.startswith("gold_") and fpath.suffix in {".jsonl", ".csv"} or fpath.suffix == ".duckdb"
        ):
            lines.extend(_inspect_arbitrary_file(fpath, source_label="pharma-gold"))

    dest = output_path or (output_dir / DEFAULT_MANIFEST_FILENAME)
    dest.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dest


def generate_variables_manifest(
    targets: list[Path],
    *,
    output_path: Path | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Inspect one or more run/fetch/pack/export directories, SQLite/DuckDB databases, or flatfiles
    and emit a consolidated `.txt` variable & column migration dictionary.
    """

    if not targets:
        raise ValueError("At least one target path is required")

    discovered_sections: list[tuple[str, Path, list[str]]] = []

    def _collect_target(target: Path) -> None:
        if not target.exists():
            raise FileNotFoundError(f"Target path does not exist: {target}")
        if target.is_file():
            if target.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
                local_txt = write_sqlite_variables_manifest(target)
                lines = (
                    local_txt.read_text(encoding="utf-8").splitlines()[1:]
                    if local_txt
                    else _build_sqlite_manifest_lines(target)[1:]
                )
                discovered_sections.append(("sqlite_warehouse", target, lines))
            else:
                discovered_sections.append(
                    ("file", target, _inspect_arbitrary_file(target, source_label=target.stem))
                )
            return

        # Directory handling
        if (target / "pack-manifest.json").exists():
            p_txt = write_pack_variables_manifest(target)
            discovered_sections.append(("pack", target, p_txt.read_text(encoding="utf-8").splitlines()[1:]))
            return
        if (target / "fetch-manifest.json").exists():
            f_txt = write_fetch_variables_manifest(target)
            discovered_sections.append(("fetch", target, f_txt.read_text(encoding="utf-8").splitlines()[1:]))
            return
        if (target / "manifest.json").exists():
            r_txt = write_run_variables_manifest(target)
            discovered_sections.append(("run", target, r_txt.read_text(encoding="utf-8").splitlines()[1:]))
            return
        if (target / "datapackage.json").exists() or (target / "records.csv").exists():
            e_txt = write_export_variables_manifest(target)
            discovered_sections.append(("export", target, e_txt.read_text(encoding="utf-8").splitlines()[1:]))
            return
        if any(p.name.startswith("gold_") and p.suffix == ".jsonl" for p in target.iterdir() if p.is_file()):
            g_txt = write_gold_export_variables_manifest(target)
            discovered_sections.append(("gold_export", target, g_txt.read_text(encoding="utf-8").splitlines()[1:]))
            return

        # Parent directory containing multiple runs, fetches, exports, or warehouses
        sub_found = False
        for sqlite_p in sorted(target.rglob("*.sqlite")):
            sub_found = True
            _collect_target(sqlite_p)
        for mf_name in ("pack-manifest.json", "fetch-manifest.json", "manifest.json"):
            for mf in sorted(target.rglob(mf_name)):
                # Avoid double-adding sub-runs inside an already added pack directory
                if mf_name == "manifest.json" and (mf.parent.parent.parent / "pack-manifest.json").exists():
                    continue
                sub_found = True
                _collect_target(mf.parent)
        if not sub_found:
            for flat in sorted(target.iterdir()):
                is_var_file = flat.name == DEFAULT_MANIFEST_FILENAME or flat.name.endswith("_variables.txt")
                if flat.is_file() and not is_var_file:
                    sub_found = True
                    _collect_target(flat)

    for t in targets:
        _collect_target(t)

    if len(targets) == 1 and output_path is None:
        t0 = targets[0]
        if t0.is_dir():
            default_dest = t0 / DEFAULT_MANIFEST_FILENAME
        elif t0.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
            default_dest = t0.with_name(f"{t0.stem}_variables.txt")
        else:
            default_dest = t0.with_name(f"{t0.name}_variables.txt")
    else:
        default_dest = output_path or Path("consolidated_variables_schema.txt")

    dest = output_path or default_dest
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Extract cross-artifact summary counts
    table_headers = 0
    variable_rows = 0
    for _, _, sec_lines in discovered_sections:
        for ln in sec_lines:
            if ln.startswith("# TABLE / ENTITY:"):
                table_headers += 1
            elif " | " in ln and not ln.startswith("ordinal | "):
                first_tok = ln.split(" | ", 1)[0].strip()
                if first_tok.isdigit() and int(first_tok) > 0:
                    variable_rows += 1

    if len(discovered_sections) == 1 and dest.exists() and output_path is None:
        # Single directory/warehouse write_* call above already wrote the exact canonical manifest.
        summary = {
            "output_path": str(dest),
            "sections_inspected": 1,
            "tables_or_entities": table_headers,
            "variables_or_columns": variable_rows,
        }
        return dest, summary

    master_lines: list[str] = [
        VARIABLES_MANIFEST_HEADER,
        "manifest_kind: consolidated_multi_database_catalog",
        f"tool_version: {__version__}",
        f"generated_at: {utc_now().isoformat()}",
        f"inspected_targets: {', '.join(str(t) for t in targets)}",
        f"sections_inspected: {len(discovered_sections)}",
        f"tables_or_entities: {table_headers}",
        f"variables_or_columns: {variable_rows}",
        "",
    ]
    for idx, (kind, src_path, sec_lines) in enumerate(discovered_sections, start=1):
        master_lines.append("=" * 100)
        master_lines.append(f"[CONSOLIDATED SOURCE {idx}/{len(discovered_sections)} — {kind.upper()}: {src_path}]")
        master_lines.append("=" * 100)
        master_lines.extend(sec_lines)
        master_lines.append("")

    dest.write_text("\n".join(master_lines).rstrip() + "\n", encoding="utf-8")
    summary = {
        "output_path": str(dest),
        "sections_inspected": len(discovered_sections),
        "tables_or_entities": table_headers,
        "variables_or_columns": variable_rows,
    }
    return dest, summary
