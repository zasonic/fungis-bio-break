"""Offline cryptographic, schema, and provenance audit for run, fetch, and pack bundles.

Inspired by reproducible genomic evidence engines (such as Rosalind), `fbb verify`
re-computes raw SHA-256 digests on disk, reconciles JSONL record counts against
manifests and statuses, enforces non-fabrication biological boundaries (`taxa=[]` on
literature, chemical, and ML records), validates SSSOM crosswalks, and optionally
audits `--commercial-safe` compliance offline.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import Field

from fungis_bio_break import __version__
from fungis_bio_break.crosswalk import validate_sssom_tsv
from fungis_bio_break.fetch import FetchManifest, load_recipes
from fungis_bio_break.models import AssertionRecord, RunManifest, SourceStatus, StrictModel, utc_now
from fungis_bio_break.packs import PackRunManifest
from fungis_bio_break.registry import load_sources
from fungis_bio_break.rights import (
    assess_recipe_commercial_safety,
    assess_record_commercial_safety,
    supports_commercial_safe_execution,
)

ArtifactKind = Literal["run", "fetch", "pack"]

TAXA_FORBIDDEN_RECORD_TYPES = frozenset(
    {"literature", "compound", "bioactivity", "ml_model", "ml_dataset"}
)
TAXA_FORBIDDEN_SOURCES = frozenset({"europe-pmc", "openalex", "pubchem", "chebi", "huggingface-hub"})


class VerificationReport(StrictModel):
    schema_version: str = "0.1.0"
    tool: str = "Fungi's Bio Break"
    tool_version: str = __version__
    target_path: str
    artifact_type: ArtifactKind
    verified: bool
    commercial_safe_checked: bool = False
    commercial_safe: bool | None = None
    checked_at: datetime = Field(default_factory=utc_now)
    sha256_verified_files: int = 0
    record_count: int = 0
    sssom_mappings_checked: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def _verify_run_dir(
    run_dir: Path,
    *,
    require_commercial_safe: bool,
) -> VerificationReport:
    errors: list[str] = []
    warnings: list[str] = []
    sha_ok = 0
    sssom_checked = 0

    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        return VerificationReport(
            target_path=str(run_dir),
            artifact_type="run",
            verified=False,
            commercial_safe_checked=require_commercial_safe,
            commercial_safe=False if require_commercial_safe else None,
            errors=[f"Missing manifest.json in {run_dir}"],
        )

    try:
        manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return VerificationReport(
            target_path=str(run_dir),
            artifact_type="run",
            verified=False,
            commercial_safe_checked=require_commercial_safe,
            commercial_safe=False if require_commercial_safe else None,
            errors=[f"Invalid RunManifest schema: {exc}"],
        )

    raw_index: dict[str, str] = {}
    for raw_entry in manifest.raw_files:
        rel_path = raw_entry.get("path")
        expected_sha = raw_entry.get("sha256")
        if not isinstance(rel_path, str) or not isinstance(expected_sha, str):
            errors.append(f"Malformed raw_files entry in manifest.json: {raw_entry}")
            continue
        disk_path = run_dir / rel_path
        if not disk_path.exists():
            errors.append(f"Missing raw payload file '{rel_path}'")
            continue
        actual_sha = _sha256_file(disk_path)
        if actual_sha != expected_sha:
            errors.append(
                f"Raw payload SHA-256 mismatch for '{rel_path}': expected {expected_sha}, got {actual_sha}"
            )
        else:
            sha_ok += 1
            raw_index[rel_path] = expected_sha

    statuses_path = run_dir / "statuses.json"
    disk_statuses: list[SourceStatus] = []
    if not statuses_path.exists():
        errors.append("Missing statuses.json")
    else:
        try:
            import json

            raw_st = json.loads(statuses_path.read_text(encoding="utf-8"))
            disk_statuses = [SourceStatus.model_validate(item) for item in raw_st]
        except Exception as exc:
            errors.append(f"Invalid statuses.json: {exc}")

    records_path = run_dir / "records.jsonl"
    records: list[AssertionRecord] = []
    if not records_path.exists():
        errors.append("Missing records.jsonl")
    else:
        for idx, line in enumerate(records_path.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                records.append(AssertionRecord.model_validate_json(stripped))
            except Exception as exc:
                errors.append(f"records.jsonl line {idx} failed AssertionRecord schema validation: {exc}")

    if len(records) != manifest.record_count:
        errors.append(
            f"Record count mismatch: manifest.record_count={manifest.record_count}, "
            f"records.jsonl has {len(records)}"
        )

    counts_by_source: dict[str, int] = {}
    for rec in records:
        counts_by_source[rec.source] = counts_by_source.get(rec.source, 0) + 1
        if rec.provenance.raw_path:
            if rec.provenance.raw_path not in raw_index:
                errors.append(
                    f"Record '{rec.record_id}' references missing or unverified raw_path "
                    f"'{rec.provenance.raw_path}'"
                )
            elif rec.provenance.raw_sha256 != raw_index[rec.provenance.raw_path]:
                errors.append(
                    f"Record '{rec.record_id}' raw_sha256 does not match manifest entry for "
                    f"'{rec.provenance.raw_path}'"
                )
        if (rec.record_type in TAXA_FORBIDDEN_RECORD_TYPES or rec.source in TAXA_FORBIDDEN_SOURCES) and rec.taxa:
            errors.append(
                f"Provenance boundary violation: record '{rec.record_id}' "
                f"(source={rec.source}, type={rec.record_type}) asserts unpermitted taxa"
            )

    for st in disk_statuses or manifest.statuses:
        observed = counts_by_source.get(st.source, 0)
        if observed != st.record_count:
            errors.append(
                f"Source '{st.source}' status record_count={st.record_count} disagrees with "
                f"records.jsonl count={observed}"
            )
        if st.status == "error":
            warnings.append(f"Source '{st.source}' recorded error status ({st.error_code}): {st.message}")
        elif not st.complete:
            warnings.append(f"Source '{st.source}' reported complete=False (bounded/partial response)")

    from fungis_bio_break.schema_manifest import DEFAULT_MANIFEST_FILENAME, VARIABLES_MANIFEST_HEADER

    var_manifest_path = run_dir / DEFAULT_MANIFEST_FILENAME
    if DEFAULT_MANIFEST_FILENAME in manifest.output_files and not var_manifest_path.exists():
        errors.append(f"Missing {DEFAULT_MANIFEST_FILENAME} declared in manifest.output_files")
    if var_manifest_path.exists():
        first_line = var_manifest_path.read_text(encoding="utf-8").splitlines()[:1]
        if not first_line or first_line[0].strip() != VARIABLES_MANIFEST_HEADER:
            errors.append(f"Malformed {DEFAULT_MANIFEST_FILENAME} header in {run_dir}")

    sssom_path = run_dir / "crosswalk.sssom.tsv"
    if sssom_path.exists():
        ok, cw_errors, mappings = validate_sssom_tsv(sssom_path)
        sssom_checked = len(mappings)
        if not ok:
            errors.extend(f"SSSOM crosswalk error: {err}" for err in cw_errors)

    comm_safe_result: bool | None = None
    if require_commercial_safe:
        sources_catalog = load_sources()
        comm_errors: list[str] = []
        for st in manifest.statuses:
            if st.status == "error" and st.error_code == "rights_restricted":
                continue
            spec = sources_catalog.get(st.source)
            if spec is None:
                comm_errors.append(f"Executed source '{st.source}' is not in registry/sources.yaml")
                continue
            exec_ok, reason = supports_commercial_safe_execution(spec)
            if not exec_ok:
                comm_errors.append(reason)
        for rec in records:
            rec_ok, reason = assess_record_commercial_safety(rec, sources_catalog.get(rec.source))
            if not rec_ok:
                comm_errors.append(reason)
        comm_safe_result = len(comm_errors) == 0
        errors.extend(comm_errors)

    return VerificationReport(
        target_path=str(run_dir),
        artifact_type="run",
        verified=len(errors) == 0,
        commercial_safe_checked=require_commercial_safe,
        commercial_safe=comm_safe_result,
        sha256_verified_files=sha_ok,
        record_count=len(records),
        sssom_mappings_checked=sssom_checked,
        errors=errors,
        warnings=warnings,
    )


def _verify_fetch_dir(
    fetch_dir: Path,
    *,
    require_commercial_safe: bool,
) -> VerificationReport:
    errors: list[str] = []
    warnings: list[str] = []
    sha_ok = 0

    manifest_path = fetch_dir / "fetch-manifest.json"
    try:
        manifest = FetchManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return VerificationReport(
            target_path=str(fetch_dir),
            artifact_type="fetch",
            verified=False,
            commercial_safe_checked=require_commercial_safe,
            commercial_safe=False if require_commercial_safe else None,
            errors=[f"Invalid FetchManifest schema: {exc}"],
        )

    payload_path = fetch_dir / manifest.local_file
    if not payload_path.exists():
        errors.append(f"Missing downloaded file '{manifest.local_file}'")
    else:
        actual_size = payload_path.stat().st_size
        if actual_size != manifest.bytes:
            errors.append(f"Byte size mismatch: manifest.bytes={manifest.bytes}, disk has {actual_size}")
        actual_sha = _sha256_file(payload_path)
        if actual_sha != manifest.sha256:
            errors.append(f"SHA-256 mismatch: manifest.sha256={manifest.sha256}, disk has {actual_sha}")
        else:
            sha_ok += 1
        if manifest.expected_sha256 and actual_sha != manifest.expected_sha256.lower():
            errors.append(
                f"Pinned expected_sha256 mismatch: expected {manifest.expected_sha256}, got {actual_sha}"
            )

    from fungis_bio_break.schema_manifest import DEFAULT_MANIFEST_FILENAME, VARIABLES_MANIFEST_HEADER

    fetch_var_path = fetch_dir / DEFAULT_MANIFEST_FILENAME
    if fetch_var_path.exists():
        first_line = fetch_var_path.read_text(encoding="utf-8").splitlines()[:1]
        if not first_line or first_line[0].strip() != VARIABLES_MANIFEST_HEADER:
            errors.append(f"Malformed {DEFAULT_MANIFEST_FILENAME} header in {fetch_dir}")

    if not manifest.checksum_pinned:
        warnings.append("Recipe did not pin an upstream expected_sha256 prior to first download")

    comm_safe_result: bool | None = None
    if require_commercial_safe:
        recipe = load_recipes().get(manifest.recipe_id)
        if recipe is None:
            errors.append(f"Recipe '{manifest.recipe_id}' not found in registry/recipes.yaml")
            comm_safe_result = False
        else:
            ok, reason = assess_recipe_commercial_safety(recipe)
            comm_safe_result = ok
            if not ok:
                errors.append(reason)

    return VerificationReport(
        target_path=str(fetch_dir),
        artifact_type="fetch",
        verified=len(errors) == 0,
        commercial_safe_checked=require_commercial_safe,
        commercial_safe=comm_safe_result,
        sha256_verified_files=sha_ok,
        record_count=1 if sha_ok else 0,
        errors=errors,
        warnings=warnings,
    )


def _verify_pack_dir(
    pack_dir: Path,
    *,
    require_commercial_safe: bool,
) -> VerificationReport:
    errors: list[str] = []
    warnings: list[str] = []
    manifest_path = pack_dir / "pack-manifest.json"
    try:
        manifest = PackRunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return VerificationReport(
            target_path=str(pack_dir),
            artifact_type="pack",
            verified=False,
            commercial_safe_checked=require_commercial_safe,
            commercial_safe=False if require_commercial_safe else None,
            errors=[f"Invalid PackRunManifest schema: {exc}"],
        )

    res_report = _verify_run_dir(
        pack_dir / manifest.resolve_run_dir,
        require_commercial_safe=require_commercial_safe,
    )
    col_report = _verify_run_dir(
        pack_dir / manifest.collect_run_dir,
        require_commercial_safe=require_commercial_safe,
    )
    errors.extend(f"[resolve] {e}" for e in res_report.errors)
    errors.extend(f"[collect] {e}" for e in col_report.errors)
    warnings.extend(f"[resolve] {w}" for w in res_report.warnings)
    warnings.extend(f"[collect] {w}" for w in col_report.warnings)

    for cite_rel in manifest.citation_files:
        if not (pack_dir / cite_rel).exists():
            errors.append(f"Missing citation report '{cite_rel}'")

    from fungis_bio_break.schema_manifest import DEFAULT_MANIFEST_FILENAME, VARIABLES_MANIFEST_HEADER

    pack_var_path = pack_dir / DEFAULT_MANIFEST_FILENAME
    if pack_var_path.exists():
        first_line = pack_var_path.read_text(encoding="utf-8").splitlines()[:1]
        if not first_line or first_line[0].strip() != VARIABLES_MANIFEST_HEADER:
            errors.append(f"Malformed {DEFAULT_MANIFEST_FILENAME} header in {pack_dir}")

    comm_safe_result: bool | None = None
    if require_commercial_safe:
        comm_safe_result = bool(res_report.commercial_safe and col_report.commercial_safe)

    return VerificationReport(
        target_path=str(pack_dir),
        artifact_type="pack",
        verified=len(errors) == 0,
        commercial_safe_checked=require_commercial_safe,
        commercial_safe=comm_safe_result,
        sha256_verified_files=res_report.sha256_verified_files + col_report.sha256_verified_files,
        record_count=res_report.record_count + col_report.record_count,
        sssom_mappings_checked=res_report.sssom_mappings_checked + col_report.sssom_mappings_checked,
        errors=errors,
        warnings=warnings,
    )


def verify_artifact_dir(
    target_dir: Path,
    *,
    require_commercial_safe: bool = False,
) -> VerificationReport:
    """Auto-detect and verify a run, fetch, or domain pack directory offline."""

    if (target_dir / "pack-manifest.json").exists():
        return _verify_pack_dir(target_dir, require_commercial_safe=require_commercial_safe)
    if (target_dir / "fetch-manifest.json").exists():
        return _verify_fetch_dir(target_dir, require_commercial_safe=require_commercial_safe)
    if (target_dir / "manifest.json").exists():
        return _verify_run_dir(target_dir, require_commercial_safe=require_commercial_safe)
    return VerificationReport(
        target_path=str(target_dir),
        artifact_type="run",
        verified=False,
        commercial_safe_checked=require_commercial_safe,
        commercial_safe=False if require_commercial_safe else None,
        errors=[
            f"No manifest.json, fetch-manifest.json, or pack-manifest.json found in {target_dir}"
        ],
    )
