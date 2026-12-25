#!/usr/bin/env python3
"""Generate docs/SOURCES.md from the canonical YAML registry."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fungis_bio_break.registry import load_sources  # noqa: E402


def escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def main() -> None:
    sources = load_sources()
    lines = [
        "# Fungal, yeast, and bacterial data source atlas",
        "",
        "> Generated from `registry/sources.yaml`. Edit the YAML, not this file.",
        "",
        "This atlas is a routing layer, not a claim that every resource has the same scope, quality,",
        "license, or taxonomic interpretation. `registry-only` means no executable adapter is shipped;",
        "it does not mean the resource is less valuable. License fields marked for verification must be",
        "checked against the upstream release before redistribution. Organism groups are routing tags for",
        "this project's fungal, yeast, bacterial, and archaeal coverage; they are not exhaustive taxonomic",
        "statements about each resource.",
        "Yeasts remain fungi, and archaea are never relabelled as bacteria.",
        "",
        "## Connector status",
        "",
        "- **live:** taxon-oriented API query implemented.",
        "- **lookup:** identifier/compound lookup implemented.",
        "- **download-only:** use the upstream versioned download; no live adapter is implied.",
        "- **registry-only:** reviewed routing metadata; implementation has not been verified.",
        "",
        "## Reviewed sources",
        "",
        "Use `fbb sources list --organism <group>` or `--modality <type>` for filtered views.",
        "",
        "| Source | Organisms | Modalities | Access | Auth | Connector | Identifiers | License / rights |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for source in sorted(sources.values(), key=lambda item: item.name.lower()):
        identifiers = ", ".join(f"`{item}`" for item in source.identifiers) or "—"
        organisms = ", ".join(source.organism_groups)
        modalities = ", ".join(source.modalities)
        license_note = source.license if source.license_verified else f"[unverified] {source.license}"
        lines.append(
            f"| [{escape(source.name)}]({source.homepage}) | {escape(organisms)} | {escape(modalities)} "
            f"| {source.access} | {source.auth} | `{source.connector}` "
            f"| {escape(identifiers)} | {escape(license_note)} |"
        )
    lines.append("")
    lines.extend(
        [
            "## Full review notes",
            "",
            "The canonical `registry/sources.yaml` contains each source's scope, official documentation,",
            "identifiers, access constraints, rights status, and review notes without duplicating them here.",
            "",
        ]
    )
    destination = ROOT / "docs" / "SOURCES.md"
    destination.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {destination.relative_to(ROOT)} with {len(sources)} sources")


if __name__ == "__main__":
    main()
