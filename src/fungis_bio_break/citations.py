"""Wave 4: Reproducible software, source, and dataset-level citation & rights reports."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from fungis_bio_break.models import AssertionRecord, RunManifest
from fungis_bio_break.registry import load_sources

CitationFormat = Literal["markdown", "bibtex", "csl-json"]


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_") or "entry"


def _extract_record_citations(records: list[AssertionRecord]) -> dict[str, list[str]]:
    gbif_datasets: set[str] = set()
    dois: set[str] = set()
    strain_dois: set[str] = set()

    for rec in records:
        attrs = rec.attributes
        if rec.source == "gbif" and attrs.get("datasetKey"):
            gbif_datasets.add(str(attrs["datasetKey"]))
        for key in ("doi", "DOI"):
            val = attrs.get(key)
            if isinstance(val, str) and val.strip():
                cleaned = val.strip()
                if rec.source in {"bacdive", "straininfo"}:
                    strain_dois.add(cleaned)
                else:
                    dois.add(cleaned)
        # Check nested BacDive General.doi if present
        general = attrs.get("General")
        if isinstance(general, dict) and isinstance(general.get("doi"), str):
            strain_dois.add(general["doi"].strip())

    return {
        "gbif_dataset_keys": sorted(gbif_datasets),
        "strain_dois": sorted(strain_dois),
        "literature_or_record_dois": sorted(dois),
    }


def _rights_warnings(license_text: str, license_verified: bool) -> list[str]:
    warnings: list[str] = []
    lower = license_text.lower()
    if not license_verified:
        warnings.append("License is UNVERIFIED in the source registry; inspect upstream release terms before reuse.")
    if "by-nc" in lower or "noncommercial" in lower:
        warnings.append("Non-commercial restriction detected; verify commercial licensing separately.")
    if "by-sa" in lower or "share-alike" in lower:
        warnings.append("Share-Alike obligation applies to adapted/derived distributions.")
    if "dsi" in lower or "benefit-sharing" in lower:
        warnings.append("Digital Sequence Information (DSI) benefit-sharing obligations may apply.")
    return warnings


def build_citation_bundle(run_dir: Path) -> dict[str, Any]:
    """Assemble structured software, upstream source, dataset DOI, and rights metadata for a run."""

    manifest_path = run_dir / "manifest.json"
    records_path = run_dir / "records.jsonl"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest.json in {run_dir}")
    manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    records: list[AssertionRecord] = []
    if records_path.exists():
        records = [
            AssertionRecord.model_validate_json(line)
            for line in records_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    registry = load_sources()
    source_entries: list[dict[str, Any]] = []
    for st in manifest.statuses:
        spec = registry.get(st.source)
        license_text = spec.license if spec else "Unknown upstream license"
        license_verified = spec.license_verified if spec else False
        source_entries.append(
            {
                "id": st.source,
                "name": spec.name if spec else st.source,
                "homepage": spec.homepage if spec else None,
                "status": st.status,
                "complete": st.complete,
                "record_count": st.record_count,
                "license": license_text,
                "license_verified": license_verified,
                "warnings": _rights_warnings(license_text, license_verified),
            }
        )

    return {
        "run_id": manifest.run_id,
        "command": manifest.command,
        "retrieved_at": manifest.completed_at.isoformat(),
        "software": {
            "name": manifest.tool,
            "version": manifest.tool_version,
            "url": "https://github.com/zasonic/fungis-bio-break",
            "license": "MIT",
        },
        "sources": source_entries,
        "record_identifiers": _extract_record_citations(records),
    }


def render_citations(bundle: dict[str, Any], fmt: CitationFormat = "markdown") -> str:
    """Render a citation bundle as Markdown, BibTeX, or CSL-JSON."""

    if fmt == "csl-json":
        year = int(bundle["retrieved_at"][:4])
        csl_items: list[dict[str, Any]] = [
            {
                "id": f"fungis_bio_break_{_slug(bundle['software']['version'])}",
                "type": "software",
                "title": bundle["software"]["name"],
                "version": bundle["software"]["version"],
                "URL": bundle["software"]["url"],
                "issued": {"date-parts": [[year]]},
                "note": f"Run ID: {bundle['run_id']}; retrieved {bundle['retrieved_at']}",
            }
        ]
        for src in bundle["sources"]:
            csl_items.append(
                {
                    "id": f"source_{_slug(src['id'])}",
                    "type": "dataset",
                    "title": src["name"],
                    "URL": src["homepage"],
                    "accessed": {"raw": bundle["retrieved_at"]},
                    "note": f"Status: {src['status']} ({src['record_count']} records). License: {src['license']}",
                }
            )
        return json.dumps(csl_items, indent=2) + "\n"

    if fmt == "bibtex":
        year = bundle["retrieved_at"][:4]
        entries = [
            (
                f"@software{{fungis_bio_break_{year},\n"
                f"  title = {{{bundle['software']['name']}}},\n"
                f"  version = {{{bundle['software']['version']}}},\n"
                f"  year = {{{year}}},\n"
                f"  url = {{{bundle['software']['url']}}},\n"
                f"  note = {{Run ID: {bundle['run_id']}; retrieved {bundle['retrieved_at']}}}\n"
                "}"
            )
        ]
        for src in bundle["sources"]:
            key = f"source_{_slug(src['id'])}_{year}"
            url_line = f"  url = {{{src['homepage']}}},\n" if src["homepage"] else ""
            entries.append(
                f"@misc{{{key},\n"
                f"  title = {{{src['name']}}},\n"
                f"{url_line}"
                f"  howpublished = {{Accessed via Fungi's Bio Break ({bundle['retrieved_at']})}},\n"
                f"  note = {{Records: {src['record_count']}; License: {src['license']}}}\n"
                "}"
            )
        return "\n\n".join(entries) + "\n"

    # Markdown report
    lines = [
        f"# Citation & Rights Report — Run `{bundle['run_id']}`",
        "",
        f"- **Command:** `{bundle['command']}`",
        f"- **Retrieved:** `{bundle['retrieved_at']}`",
        (
            f"- **Software:** {bundle['software']['name']} v{bundle['software']['version']} "
            f"({bundle['software']['url']}; MIT License)"
        ),
        "",
        "## Upstream Sources Queried",
        "",
        "| Source | Status | Complete | Records | License Verified | Rights / License |",
        "|---|---|---|---:|---|---|",
    ]
    for src in bundle["sources"]:
        name_col = f"[{src['name']}]({src['homepage']})" if src["homepage"] else src["name"]
        lines.append(
            f"| {name_col} | `{src['status']}` | `{str(src['complete']).lower()}` | {src['record_count']} "
            f"| `{'yes' if src['license_verified'] else 'no'}` | {src['license']} |"
        )

    warnings = [
        (src["name"], w)
        for src in bundle["sources"]
        for w in src["warnings"]
    ]
    if warnings:
        lines.extend(["", "## Rights & Attribution Warnings", ""])
        for name, warning in warnings:
            lines.append(f"- **{name}:** {warning}")

    ids = bundle["record_identifiers"]
    if any(ids.values()):
        lines.extend(["", "## Extracted Dataset & Record Identifiers to Cite", ""])
        if ids["gbif_dataset_keys"]:
            lines.append("- **GBIF Dataset Keys:** " + ", ".join(f"`{k}`" for k in ids["gbif_dataset_keys"]))
        if ids["strain_dois"]:
            lines.append("- **Versioned Strain DOIs:** " + ", ".join(f"`{d}`" for d in ids["strain_dois"]))
        if ids["literature_or_record_dois"]:
            doi_list = ", ".join(f"`{d}`" for d in ids["literature_or_record_dois"])
            lines.append(f"- **Record/Literature DOIs:** {doi_list}")

    lines.append("")
    return "\n".join(lines)


def write_citations(
    run_dir: Path,
    *,
    fmt: CitationFormat = "markdown",
    output_path: Path | None = None,
) -> tuple[Path, str]:
    bundle = build_citation_bundle(run_dir)
    rendered = render_citations(bundle, fmt=fmt)
    ext = {"markdown": "citations.md", "bibtex": "citations.bib", "csl-json": "citations.csl.json"}[fmt]
    dest = output_path or (run_dir / ext)
    dest.write_text(rendered, encoding="utf-8")
    return dest, rendered
