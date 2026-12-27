"""Wave 3: Explicit SSSOM taxonomy crosswalks and conflict reporting.

Candidate crosswalks are generated pairwise across sources from a run without ever
promoting string similarity to skos:exactMatch. Synonym, homonym, rank, and
one-to-many conflicts remain explicitly visible for human review.
"""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from fungis_bio_break import __version__
from fungis_bio_break.models import AssertionRecord, StrictModel, TaxonAssertion, utc_now

Predicate = Literal[
    "skos:exactMatch",
    "skos:closeMatch",
    "skos:broadMatch",
    "skos:narrowMatch",
    "skos:relatedMatch",
]
ReviewStatus = Literal["unreviewed_candidate", "approved", "rejected", "needs_review"]

CURIE_MAP: dict[str, str] = {
    "gbif": "https://www.gbif.org/species/",
    "ncbitaxon": "https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=",
    "clb": "https://www.checklistbank.org/dataset/",
    "bacdive": "https://bacdive.dsmz.de/strain/",
    "straininfo": "https://straininfo.dsmz.de/strain/",
    "uniprot": "https://www.uniprot.org/taxonomy/",
    "gnverifier": "https://verifier.globalnames.org/",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "semapv": "https://w3id.org/semapv/vocab/",
}

SSSOM_COLUMNS = [
    "subject_id",
    "subject_label",
    "predicate_id",
    "object_id",
    "object_label",
    "mapping_justification",
    "confidence",
    "subject_source",
    "object_source",
    "review_status",
    "comment",
]


class CrosswalkMapping(StrictModel):
    subject_id: str
    subject_label: str
    predicate_id: Predicate
    object_id: str
    object_label: str
    mapping_justification: str
    confidence: float | None = None
    subject_source: str
    object_source: str
    review_status: ReviewStatus = "unreviewed_candidate"
    comment: str = ""


class CrosswalkConflict(StrictModel):
    conflict_type: Literal[
        "rank_mismatch",
        "status_conflict",
        "one_to_many_or_homonym",
        "name_divergence",
    ]
    sources: list[str]
    identifiers: list[str]
    detail: str


class CrosswalkReport(StrictModel):
    schema_version: str = "0.1.0"
    tool: str = "Fungi's Bio Break"
    tool_version: str = __version__
    run_id: str
    generated_at: datetime = Field(default_factory=utc_now)
    mapping_set_version: str
    mapping_count: int
    conflict_count: int
    mappings: list[CrosswalkMapping]
    conflicts: list[CrosswalkConflict]
    limitations: list[str]


def _taxon_curie(record: AssertionRecord, taxon: TaxonAssertion) -> str:
    if record.source == "gbif" and taxon.gbif_usage_key:
        return f"gbif:{taxon.gbif_usage_key}"
    if record.source == "ncbi-taxonomy" and taxon.ncbi_taxon_id is not None:
        return f"ncbitaxon:{taxon.ncbi_taxon_id}"
    if taxon.ncbi_taxon_id is not None and record.source in {"uniprot", "alphafold-db", "straininfo"}:
        return f"ncbitaxon:{taxon.ncbi_taxon_id}"
    if record.source == "checklistbank" and taxon.source_taxon_id:
        return f"clb:{taxon.source_taxon_id}"
    if record.source == "global-names-verifier":
        return f"gnverifier:{record.source_record_id}"
    if taxon.source_taxon_id:
        return f"{record.source}:{taxon.source_taxon_id}"
    return record.record_id


def _canonical_name(name: str) -> str:
    return " ".join(name.strip().lower().split())


def _normalize_rank(rank: str | None) -> str | None:
    if not rank:
        return None
    return rank.strip().lower()


def _normalize_status(status: str | None) -> str | None:
    if not status:
        return None
    lower = status.strip().lower()
    if "synonym" in lower:
        return "synonym"
    if "accept" in lower:
        return "accepted"
    if "homonym" in lower:
        return "homonym"
    if "doubt" in lower:
        return "doubtful"
    return lower


def _load_run_records(run_dir: Path) -> tuple[str, list[AssertionRecord]]:
    manifest_path = run_dir / "manifest.json"
    records_path = run_dir / "records.jsonl"
    if not records_path.exists():
        raise FileNotFoundError(f"Missing records.jsonl in {run_dir}")
    run_id = run_dir.name
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        run_id = manifest.get("run_id", run_id)
    records: list[AssertionRecord] = []
    for line in records_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            records.append(AssertionRecord.model_validate_json(line))
    return run_id, records


def build_crosswalk(run_dir: Path, *, output_dir: Path | None = None) -> tuple[Path, Path, CrosswalkReport]:
    """Build pairwise candidate SSSOM crosswalks and conflict reports from a run directory."""

    run_id, records = _load_run_records(run_dir)
    dest = output_dir or run_dir
    dest.mkdir(parents=True, exist_ok=True)

    # Extract distinct taxon assertions grouped by source.
    by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_per_source: set[tuple[str, str, str]] = set()
    for record in records:
        for taxon in record.taxa:
            curie = _taxon_curie(record, taxon)
            key = (taxon.source, curie, _canonical_name(taxon.scientific_name))
            if key in seen_per_source:
                continue
            seen_per_source.add(key)
            by_source[taxon.source].append(
                {
                    "curie": curie,
                    "label": taxon.scientific_name,
                    "canonical": _canonical_name(taxon.scientific_name),
                    "rank": _normalize_rank(taxon.rank),
                    "status": _normalize_status(taxon.status),
                    "source": taxon.source,
                }
            )

    conflicts: list[CrosswalkConflict] = []
    mappings: list[CrosswalkMapping] = []

    # Check within-source one-to-many / homonym ambiguity (multiple distinct IDs for same canonical name).
    for src, items in sorted(by_source.items()):
        by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in items:
            by_name[item["canonical"]].append(item)
        for cname, matches in by_name.items():
            unique_ids = sorted({m["curie"] for m in matches})
            if len(unique_ids) > 1:
                conflicts.append(
                    CrosswalkConflict(
                        conflict_type="one_to_many_or_homonym",
                        sources=[src],
                        identifiers=unique_ids,
                        detail=f"Source '{src}' returned {len(unique_ids)} distinct IDs for name '{cname}'",
                    )
                )

    source_names = sorted(by_source)
    for i, src_a in enumerate(source_names):
        for src_b in source_names[i + 1 :]:
            items_a = by_source[src_a]
            items_b = by_source[src_b]
            # Track one-to-many across source pair
            a_to_b: dict[str, set[str]] = defaultdict(set)
            b_to_a: dict[str, set[str]] = defaultdict(set)

            for a in items_a:
                for b in items_b:
                    same_name = a["canonical"] == b["canonical"]
                    reasons: list[str] = []
                    predicate: Predicate = "skos:closeMatch"
                    confidence = 0.7 if same_name else 0.3

                    if not same_name:
                        predicate = "skos:relatedMatch"
                        reasons.append("scientific names differ")
                        conflicts.append(
                            CrosswalkConflict(
                                conflict_type="name_divergence",
                                sources=[src_a, src_b],
                                identifiers=[a["curie"], b["curie"]],
                                detail=f"'{a['label']}' ({src_a}) vs '{b['label']}' ({src_b})",
                            )
                        )

                    if a["rank"] and b["rank"] and a["rank"] != b["rank"]:
                        predicate = "skos:relatedMatch"
                        confidence = min(confidence, 0.4)
                        reasons.append(f"rank mismatch: {a['rank']} vs {b['rank']}")
                        conflicts.append(
                            CrosswalkConflict(
                                conflict_type="rank_mismatch",
                                sources=[src_a, src_b],
                                identifiers=[a["curie"], b["curie"]],
                                detail=f"Rank disagreement: {a['rank']} ({a['curie']}) vs {b['rank']} ({b['curie']})",
                            )
                        )

                    if a["status"] and b["status"] and a["status"] != b["status"]:
                        predicate = "skos:relatedMatch"
                        confidence = min(confidence, 0.4)
                        reasons.append(f"status conflict: {a['status']} vs {b['status']}")
                        conflicts.append(
                            CrosswalkConflict(
                                conflict_type="status_conflict",
                                sources=[src_a, src_b],
                                identifiers=[a["curie"], b["curie"]],
                                detail=(
                                    f"Taxonomic status disagreement: {a['status']} ({a['curie']}) "
                                    f"vs {b['status']} ({b['curie']})"
                                ),
                            )
                        )

                    if same_name:
                        a_to_b[a["curie"]].add(b["curie"])
                        b_to_a[b["curie"]].add(a["curie"])

                    comment = (
                        "; ".join(reasons)
                        if reasons
                        else "Lexical match candidate only; human curation required before skos:exactMatch"
                    )
                    mappings.append(
                        CrosswalkMapping(
                            subject_id=a["curie"],
                            subject_label=a["label"],
                            predicate_id=predicate,
                            object_id=b["curie"],
                            object_label=b["label"],
                            mapping_justification="semapv:LexicalMatching",
                            confidence=confidence,
                            subject_source=src_a,
                            object_source=src_b,
                            review_status="needs_review" if reasons else "unreviewed_candidate",
                            comment=comment,
                        )
                    )

            for sid, targets in a_to_b.items():
                if len(targets) > 1:
                    conflicts.append(
                        CrosswalkConflict(
                            conflict_type="one_to_many_or_homonym",
                            sources=[src_a, src_b],
                            identifiers=[sid, *sorted(targets)],
                            detail=f"One-to-many lexical match: {sid} maps to {len(targets)} IDs in {src_b}",
                        )
                    )
            for oid, subjects in b_to_a.items():
                if len(subjects) > 1:
                    conflicts.append(
                        CrosswalkConflict(
                            conflict_type="one_to_many_or_homonym",
                            sources=[src_a, src_b],
                            identifiers=[*sorted(subjects), oid],
                            detail=f"Many-to-one lexical match: {len(subjects)} IDs in {src_a} map to {oid}",
                        )
                    )

    report = CrosswalkReport(
        run_id=run_id,
        mapping_set_version=f"{run_id}-v1",
        mapping_count=len(mappings),
        conflict_count=len(conflicts),
        mappings=mappings,
        conflicts=conflicts,
        limitations=[
            "No candidate match is promoted to skos:exactMatch from name strings alone.",
            "Transitive equivalence is never inferred across source pairs.",
            "Review conflict reports (synonym, homonym, rank, one-to-many) before downstream joins.",
        ],
    )

    sssom_path = dest / "crosswalk.sssom.tsv"
    conflicts_path = dest / "crosswalk-conflicts.json"
    write_sssom_tsv(sssom_path, report)
    conflicts_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return sssom_path, conflicts_path, report


def write_sssom_tsv(path: Path, report: CrosswalkReport) -> None:
    """Serialize a CrosswalkReport as a standard SSSOM TSV with YAML front-matter comments."""

    header = {
        "mapping_set_id": f"https://github.com/zasonic/fungis-bio-break/runs/{report.run_id}/crosswalk.sssom.tsv",
        "mapping_set_version": report.mapping_set_version,
        "mapping_set_title": f"Fungi's Bio Break candidate crosswalk for run {report.run_id}",
        "license": "https://creativecommons.org/publicdomain/zero/1.0/",
        "creator_label": [f"Fungi's Bio Break {report.tool_version}"],
        "curie_map": CURIE_MAP,
        "comment": "Candidate mappings only; skos:exactMatch requires manual curation.",
    }
    yaml_lines = yaml.safe_dump(header, sort_keys=False).splitlines()
    buf = io.StringIO()
    for line in yaml_lines:
        buf.write(f"# {line}\n")
    writer = csv.DictWriter(buf, fieldnames=SSSOM_COLUMNS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for mapping in report.mappings:
        writer.writerow(
            {
                "subject_id": mapping.subject_id,
                "subject_label": mapping.subject_label,
                "predicate_id": mapping.predicate_id,
                "object_id": mapping.object_id,
                "object_label": mapping.object_label,
                "mapping_justification": mapping.mapping_justification,
                "confidence": "" if mapping.confidence is None else f"{mapping.confidence:.2f}",
                "subject_source": mapping.subject_source,
                "object_source": mapping.object_source,
                "review_status": mapping.review_status,
                "comment": mapping.comment,
            }
        )
    path.write_text(buf.getvalue(), encoding="utf-8")


def validate_sssom_tsv(path: Path) -> tuple[bool, list[str], list[CrosswalkMapping]]:
    """Validate an SSSOM TSV and enforce provenance guardrails on skos:exactMatch."""

    text = path.read_text(encoding="utf-8")
    header_lines: list[str] = []
    body_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("#") and not body_lines:
            header_lines.append(line[1:].lstrip(" "))
        else:
            body_lines.append(line)

    errors: list[str] = []
    if not header_lines:
        errors.append("Missing SSSOM YAML metadata header block (#-prefixed lines)")
    else:
        meta = yaml.safe_load("\n".join(header_lines)) or {}
        for required_meta in ("mapping_set_id", "mapping_set_version", "curie_map"):
            if required_meta not in meta:
                errors.append(f"Missing required SSSOM header key: '{required_meta}'")

    mappings: list[CrosswalkMapping] = []
    reader = csv.DictReader(io.StringIO("\n".join(body_lines)), delimiter="\t")
    if not reader.fieldnames or not {"subject_id", "predicate_id", "object_id", "mapping_justification"} <= set(
        reader.fieldnames
    ):
        errors.append("Missing required SSSOM TSV columns")
        return False, errors, mappings

    for idx, row in enumerate(reader, start=1):
        try:
            conf_raw = (row.get("confidence") or "").strip()
            mapping = CrosswalkMapping(
                subject_id=row["subject_id"].strip(),
                subject_label=(row.get("subject_label") or "").strip(),
                predicate_id=row["predicate_id"].strip(),  # type: ignore[arg-type]
                object_id=row["object_id"].strip(),
                object_label=(row.get("object_label") or "").strip(),
                mapping_justification=row["mapping_justification"].strip(),
                confidence=float(conf_raw) if conf_raw else None,
                subject_source=(row.get("subject_source") or "").strip(),
                object_source=(row.get("object_source") or "").strip(),
                review_status=(row.get("review_status") or "unreviewed_candidate").strip(),  # type: ignore[arg-type]
                comment=(row.get("comment") or "").strip(),
            )
        except Exception as exc:
            errors.append(f"Row {idx} schema error: {exc}")
            continue

        if mapping.predicate_id == "skos:exactMatch" and mapping.mapping_justification == "semapv:LexicalMatching":
            errors.append(
                f"Row {idx} violates identity policy: "
                "skos:exactMatch cannot be asserted from semapv:LexicalMatching alone"
            )
        if mapping.predicate_id == "skos:exactMatch" and mapping.review_status != "approved":
            errors.append(
                f"Row {idx} violates identity policy: skos:exactMatch requires review_status='approved'"
            )
        mappings.append(mapping)

    return len(errors) == 0, errors, mappings
