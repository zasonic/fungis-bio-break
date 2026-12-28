"""Wave 5: Declarative, fault-isolated domain packs composing live runs, crosswalks, and recipes.

Domain packs coordinate multi-source name resolution, taxon collection, candidate SSSOM
crosswalk generation, citation/rights reports, and pointers to versioned download recipes,
Hugging Face foundation models, and specialist registry sources. Optional upstream failures
remain visible in statuses and `degraded_sources` without fabricating records or blocking
pack completion.
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field, TypeAdapter

from fungis_bio_break import __version__
from fungis_bio_break.citations import write_citations
from fungis_bio_break.connectors.base import BaseConnector
from fungis_bio_break.connectors.factory import CONNECTORS
from fungis_bio_break.crosswalk import build_crosswalk
from fungis_bio_break.fetch import load_recipes
from fungis_bio_break.models import SourceStatus, StrictModel, utc_now
from fungis_bio_break.registry import load_sources
from fungis_bio_break.rights import assess_recipe_commercial_safety, supports_commercial_safe_execution
from fungis_bio_break.runner import execute, new_run_id

GBIFKingdom = Literal["Fungi", "Bacteria", "Archaea"]


class DomainPack(StrictModel):
    id: str
    title: str
    version: str
    summary: str
    organism_groups: list[str] = Field(min_length=1)
    default_gbif_kingdom: GBIFKingdom = "Fungi"
    resolve_sources: list[str] = Field(min_length=1)
    collect_sources: list[str] = Field(min_length=1)
    lookup_sources: list[str] = Field(default_factory=list)
    recipes: list[str] = Field(default_factory=list)
    reference_sources: list[str] = Field(default_factory=list)
    rights_notes: list[str] = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)


class PackRunManifest(StrictModel):
    schema_version: str = "0.1.0"
    tool: str = "Fungi's Bio Break"
    tool_version: str = __version__
    pack_run_id: str
    pack_id: str
    pack_title: str
    pack_version: str
    taxon_name: str
    gbif_kingdom: GBIFKingdom
    limit: int
    commercial_safe: bool = False
    started_at: datetime
    completed_at: datetime
    resolve_run_id: str
    resolve_run_dir: str
    resolve_record_count: int
    resolve_statuses: list[SourceStatus]
    collect_run_id: str
    collect_run_dir: str
    collect_record_count: int
    collect_statuses: list[SourceStatus]
    crosswalk_sssom_path: str
    crosswalk_conflicts_path: str
    crosswalk_mapping_count: int
    crosswalk_conflict_count: int
    citation_files: list[str]
    degraded_sources: list[str]
    skipped_for_rights: list[str] = Field(default_factory=list)
    lookup_sources: list[str]
    recommended_recipes: list[dict[str, Any]]
    recommended_models: list[dict[str, Any]] = Field(default_factory=list)
    reference_sources: list[dict[str, Any]]
    rights_notes: list[str]
    limitations: list[str]


def packs_path() -> Path:
    try:
        return Path(str(files("fungis_bio_break").joinpath("data/packs.yaml")))
    except (TypeError, FileNotFoundError):
        return Path(__file__).resolve().parents[2] / "registry" / "packs.yaml"


def _supports_operation(source_id: str, method_name: str) -> bool:
    cls = CONNECTORS.get(source_id)
    if cls is None:
        return False
    return getattr(cls, method_name, None) is not getattr(BaseConnector, method_name)


@lru_cache(maxsize=1)
def load_packs() -> dict[str, DomainPack]:
    path = packs_path()
    if not path.exists():
        path = Path(__file__).resolve().parents[2] / "registry" / "packs.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    packs = TypeAdapter(list[DomainPack]).validate_python(payload["packs"])

    known_sources = load_sources()
    known_recipes = load_recipes()
    result: dict[str, DomainPack] = {}
    for pack in packs:
        if pack.id in result:
            raise ValueError(f"Duplicate domain pack id '{pack.id}'")
        for sid in (*pack.resolve_sources, *pack.collect_sources, *pack.lookup_sources, *pack.reference_sources):
            if sid not in known_sources:
                raise ValueError(f"Pack '{pack.id}' references unknown source_id '{sid}'")
        for sid in pack.resolve_sources:
            if not _supports_operation(sid, "resolve"):
                raise ValueError(f"Pack '{pack.id}' lists non-resolvable source '{sid}' in resolve_sources")
        for sid in pack.collect_sources:
            if not _supports_operation(sid, "collect_taxon"):
                raise ValueError(f"Pack '{pack.id}' lists non-collectable source '{sid}' in collect_sources")
        for sid in pack.lookup_sources:
            if not _supports_operation(sid, "lookup"):
                raise ValueError(f"Pack '{pack.id}' lists non-lookup source '{sid}' in lookup_sources")
        for rid in pack.recipes:
            if rid not in known_recipes:
                raise ValueError(f"Pack '{pack.id}' references unknown download recipe '{rid}'")
        result[pack.id] = pack
    return result


def get_pack(pack_id: str) -> DomainPack:
    packs = load_packs()
    try:
        return packs[pack_id]
    except KeyError as exc:
        choices = ", ".join(sorted(packs))
        raise ValueError(f"Unknown domain pack '{pack_id}'. Choose from: {choices}") from exc


def run_pack(
    pack_id: str,
    taxon_name: str,
    *,
    limit: int = 10,
    output_root: Path = Path("runs"),
    gbif_kingdom: GBIFKingdom | None = None,
    commercial_safe: bool = False,
    extra_options: dict[str, Any] | None = None,
) -> tuple[Path, PackRunManifest]:
    """Execute a domain pack's resolution, collection, SSSOM crosswalk, and citation workflow."""

    pack = get_pack(pack_id)
    kingdom: GBIFKingdom = gbif_kingdom or pack.default_gbif_kingdom
    options: dict[str, Any] = {"gbif_kingdom": kingdom, **(extra_options or {})}
    if commercial_safe:
        options["commercial_safe"] = True

    sources_catalog = load_sources()
    skipped_rights: set[str] = set()
    if commercial_safe:
        resolve_sources = []
        for sid in pack.resolve_sources:
            if supports_commercial_safe_execution(sources_catalog[sid])[0]:
                resolve_sources.append(sid)
            else:
                skipped_rights.add(sid)
        collect_sources = []
        for sid in pack.collect_sources:
            if supports_commercial_safe_execution(sources_catalog[sid])[0]:
                collect_sources.append(sid)
            else:
                skipped_rights.add(sid)
        lookup_sources = [
            sid for sid in pack.lookup_sources if supports_commercial_safe_execution(sources_catalog[sid])[0]
        ]
    else:
        resolve_sources = list(pack.resolve_sources)
        collect_sources = list(pack.collect_sources)
        lookup_sources = list(pack.lookup_sources)

    started_at = utc_now()
    pack_run_id = f"pack-{pack.id}-{new_run_id()}"
    pack_dir = output_root / pack_run_id
    pack_dir.mkdir(parents=True, exist_ok=True)

    resolve_dir, resolve_manifest = execute(
        "resolve",
        resolve_sources,
        taxon_name,
        limit=limit,
        output_root=pack_dir / "resolve",
        options=options,
    )
    collect_dir, collect_manifest = execute(
        "collect_taxon",
        collect_sources,
        taxon_name,
        limit=limit,
        output_root=pack_dir / "collect",
        options=options,
    )

    sssom_path, conflicts_path, cw_report = build_crosswalk(resolve_dir)
    resolve_cite, _ = write_citations(resolve_dir, fmt="markdown")
    collect_cite, _ = write_citations(collect_dir, fmt="markdown")

    degraded = sorted(
        {
            st.source
            for st in (*resolve_manifest.statuses, *collect_manifest.statuses)
            if st.status == "error"
        }
    )

    recipes_catalog = load_recipes()
    recommended_recipes = [
        {
            "id": rid,
            "title": recipes_catalog[rid].title,
            "version": recipes_catalog[rid].version,
            "license": recipes_catalog[rid].license,
            "license_verified": recipes_catalog[rid].license_verified,
            "commercial_safe": assess_recipe_commercial_safety(recipes_catalog[rid])[0],
        }
        for rid in pack.recipes
        if not commercial_safe or assess_recipe_commercial_safety(recipes_catalog[rid])[0]
    ]

    from fungis_bio_break.models_hub import models_for_pack

    recommended_models = [
        {
            "id": m.id,
            "hf_repo_id": m.hf_repo_id,
            "repo_type": m.repo_type,
            "title": m.title,
            "task": m.task,
            "pinned_revision": m.pinned_revision,
            "license": m.license,
            "commercial_safe": m.commercial_safe,
        }
        for m in models_for_pack(pack.id, commercial_safe_only=commercial_safe)
    ]

    reference_entries = [
        {
            "id": sid,
            "name": sources_catalog[sid].name,
            "homepage": sources_catalog[sid].homepage,
            "connector": sources_catalog[sid].connector,
            "license": sources_catalog[sid].license,
        }
        for sid in pack.reference_sources
    ]

    manifest = PackRunManifest(
        pack_run_id=pack_run_id,
        pack_id=pack.id,
        pack_title=pack.title,
        pack_version=pack.version,
        taxon_name=taxon_name,
        gbif_kingdom=kingdom,
        limit=limit,
        commercial_safe=commercial_safe,
        started_at=started_at,
        completed_at=utc_now(),
        resolve_run_id=resolve_manifest.run_id,
        resolve_run_dir=str(resolve_dir.relative_to(pack_dir)),
        resolve_record_count=resolve_manifest.record_count,
        resolve_statuses=resolve_manifest.statuses,
        collect_run_id=collect_manifest.run_id,
        collect_run_dir=str(collect_dir.relative_to(pack_dir)),
        collect_record_count=collect_manifest.record_count,
        collect_statuses=collect_manifest.statuses,
        crosswalk_sssom_path=str(sssom_path.relative_to(pack_dir)),
        crosswalk_conflicts_path=str(conflicts_path.relative_to(pack_dir)),
        crosswalk_mapping_count=cw_report.mapping_count,
        crosswalk_conflict_count=cw_report.conflict_count,
        citation_files=[
            str(resolve_cite.relative_to(pack_dir)),
            str(collect_cite.relative_to(pack_dir)),
        ],
        degraded_sources=degraded,
        skipped_for_rights=sorted(skipped_rights),
        lookup_sources=lookup_sources,
        recommended_recipes=recommended_recipes,
        recommended_models=recommended_models,
        reference_sources=reference_entries,
        rights_notes=pack.rights_notes,
        limitations=pack.limitations,
    )
    (pack_dir / "pack-manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    from fungis_bio_break.schema_manifest import write_pack_variables_manifest

    write_pack_variables_manifest(pack_dir, manifest=manifest)
    return pack_dir, manifest
