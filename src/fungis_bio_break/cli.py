"""Command-line interface for Fungi's Bio Break."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from fungis_bio_break import __version__
from fungis_bio_break.citations import write_citations
from fungis_bio_break.crosswalk import build_crosswalk, validate_sssom_tsv
from fungis_bio_break.export import export_duckdb, export_frictionless, export_rocrate, export_tabular
from fungis_bio_break.fetch import fetch_recipe, get_recipe, load_recipes
from fungis_bio_break.mcp_server import serve_stdio
from fungis_bio_break.models_hub import get_model, inspect_model, load_models
from fungis_bio_break.packs import get_pack, load_packs, run_pack
from fungis_bio_break.registry import get_source, load_sources
from fungis_bio_break.rights import assess_recipe_commercial_safety, supports_commercial_safe_execution
from fungis_bio_break.runner import execute
from fungis_bio_break.verify import verify_artifact_dir

DEFAULT_COLLECT = ["gbif", "uniprot", "europe-pmc", "rcsb-pdb"]
DEFAULT_RESOLVE = ["gbif", "ncbi-taxonomy"]


def _split_sources(value: str) -> list[str]:
    return list(dict.fromkeys(item.strip() for item in value.split(",") if item.strip()))


def _print_sources(sources: list, as_json: bool) -> None:
    if as_json:
        print(json.dumps([s.model_dump(mode="json") for s in sources], indent=2))
        return
    if not sources:
        print("No sources match the filter.")
        return
    print(f"{'ID':<26} {'ACCESS':<10} {'AUTH':<9} {'CONNECTOR':<14} NAME")
    for source in sources:
        print(f"{source.id:<26} {source.access:<10} {source.auth:<9} {source.connector:<14} {source.name}")


def _print_recipes(recipes: list, as_json: bool) -> None:
    if as_json:
        print(json.dumps([r.model_dump(mode="json") for r in recipes], indent=2))
        return
    if not recipes:
        print("No recipes configured.")
        return
    print(f"{'ID':<28} {'SOURCE':<24} {'VERIFIED':<9} {'VERSION':<14} TITLE")
    for recipe in recipes:
        verified = "yes" if recipe.license_verified else "no"
        print(f"{recipe.id:<28} {recipe.source_id:<24} {verified:<9} {recipe.version:<14} {recipe.title}")


def _print_packs(packs: list, as_json: bool) -> None:
    if as_json:
        print(json.dumps([p.model_dump(mode="json") for p in packs], indent=2))
        return
    if not packs:
        print("No domain packs match the filter.")
        return
    print(f"{'ID':<24} {'ORGANISMS':<28} {'KINGDOM':<10} TITLE")
    for pack in packs:
        orgs = ",".join(pack.organism_groups)
        print(f"{pack.id:<24} {orgs:<28} {pack.default_gbif_kingdom:<10} {pack.title}")


def _print_models(models: list, as_json: bool) -> None:
    if as_json:
        print(json.dumps([m.model_dump(mode="json") for m in models], indent=2))
        return
    if not models:
        print("No foundation models match the filter.")
        return
    print(f"{'ID':<26} {'TYPE':<8} {'COMM-SAFE':<10} {'REVISION':<14} HF REPO")
    for model in models:
        cs = "yes" if model.commercial_safe else "no"
        print(f"{model.id:<26} {model.repo_type:<8} {cs:<10} {model.pinned_revision[:12]:<14} {model.hf_repo_id}")


def _print_feeds(feeds: list, as_json: bool) -> None:
    if as_json:
        print(json.dumps([f.model_dump(mode="json") for f in feeds], indent=2))
        return
    if not feeds:
        print("No feeds match the filter.")
        return
    print(f"{'ID':<38} {'PROTOCOL':<22} {'SOURCE':<22} TITLE")
    for feed in feeds:
        print(f"{feed.id:<38} {feed.protocol:<22} {feed.source_id:<22} {feed.title}")


def _print_run(run_dir: Path, manifest) -> None:
    print(f"Run: {manifest.run_id}")
    for status in manifest.statuses:
        detail = f" — {status.message}" if status.message else ""
        print(f"  {status.source}: {status.status} ({status.record_count} records){detail}")
    print(f"Records: {manifest.record_count}")
    print(f"Output: {run_dir}")


def _print_pack_run(pack_dir: Path, manifest) -> None:
    print(f"Pack Run: {manifest.pack_run_id} ({manifest.pack_title})")
    print(f"Taxon: {manifest.taxon_name} (GBIF kingdom: {manifest.gbif_kingdom})")
    if manifest.skipped_for_rights:
        print(f"Skipped by --commercial-safe: {', '.join(manifest.skipped_for_rights)}")
    print(f"Resolve ({manifest.resolve_record_count} records):")
    for status in manifest.resolve_statuses:
        detail = f" — {status.message}" if status.message else ""
        print(f"  {status.source}: {status.status} ({status.record_count} records){detail}")
    print(f"Collect ({manifest.collect_record_count} records):")
    for status in manifest.collect_statuses:
        detail = f" — {status.message}" if status.message else ""
        print(f"  {status.source}: {status.status} ({status.record_count} records){detail}")
    print(
        f"Crosswalk: {manifest.crosswalk_mapping_count} candidate mappings, "
        f"{manifest.crosswalk_conflict_count} conflicts flagged"
    )
    if manifest.degraded_sources:
        print(f"Degraded sources (isolated): {', '.join(manifest.degraded_sources)}")
    print(f"Output: {pack_dir}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fbb",
        description="Provenance-first fungal, yeast, and bacterial data aggregation.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sources = sub.add_parser("sources", help="inspect the fungal, yeast, and bacterial source atlas")
    source_sub = sources.add_subparsers(dest="source_command", required=True)
    listing = source_sub.add_parser("list", help="list registered sources")
    listing.add_argument("--modality", help="filter by modality, e.g. taxonomy or genomics")
    listing.add_argument("--organism", help="filter by organism group, e.g. fungi, yeast, bacteria, or archaea")
    listing.add_argument("--connector", choices=["live", "lookup", "download-only", "registry-only"])
    listing.add_argument(
        "--commercial-safe",
        action="store_true",
        help="only include sources verified for commercial-safe execution or per-record license filtering",
    )
    listing.add_argument("--json", action="store_true", help="emit complete source metadata as JSON")
    show = source_sub.add_parser("show", help="show one source registry entry")
    show.add_argument("source_id")
    source_sub.add_parser("validate", help="validate registry schema and connector declarations")

    resolve = sub.add_parser("resolve", help="resolve a scientific name without forcing cross-source consensus")
    resolve.add_argument("name")
    resolve.add_argument("--sources", default=",".join(DEFAULT_RESOLVE))
    resolve.add_argument("--limit", type=int, default=10)
    resolve.add_argument(
        "--gbif-kingdom",
        choices=["Fungi", "Bacteria", "Archaea"],
        default="Fungi",
        help="GBIF-only organism scope; does not filter other sources",
    )
    resolve.add_argument(
        "--commercial-safe",
        action="store_true",
        help="exclude sources lacking verified commercial-safe licenses",
    )
    resolve.add_argument("--output-root", type=Path, default=Path("runs"))

    collect = sub.add_parser("collect", help="collect bounded records for a scientific name")
    collect.add_argument("name")
    collect.add_argument("--sources", default=",".join(DEFAULT_COLLECT))
    collect.add_argument(
        "--limit",
        type=int,
        default=10,
        help="requested upper bound per source (1–300); per-source page caps may be lower",
    )
    collect.add_argument(
        "--gbif-kingdom",
        choices=["Fungi", "Bacteria", "Archaea"],
        default="Fungi",
        help="GBIF-only organism scope; does not filter other sources",
    )
    collect.add_argument(
        "--commercial-safe",
        action="store_true",
        help="enforce commercial-safe source exclusions and CC0/CC-BY occurrence & media filters",
    )
    collect.add_argument("--output-root", type=Path, default=Path("runs"))

    compound = sub.add_parser("compound", help="look up PubChem compound properties; no organism origin inferred")
    compound.add_argument(
        "identifier",
        help="compound name/synonym, CID (cid:<CID>), or 27-character InChIKey (inchikey:<KEY>)",
    )
    compound.add_argument(
        "--namespace",
        choices=["auto", "name", "cid", "inchikey"],
        default="auto",
        help="PubChem identifier namespace (default: auto-detect prefix or 27-char InChIKey, else name)",
    )
    compound.add_argument("--limit", type=int, default=10)
    compound.add_argument("--commercial-safe", action="store_true")
    compound.add_argument("--output-root", type=Path, default=Path("runs"))

    alphafold = sub.add_parser("alphafold", help="look up an AlphaFold DB model by UniProt accession")
    alphafold.add_argument("accession")
    alphafold.add_argument("--limit", type=int, default=10)
    alphafold.add_argument("--commercial-safe", action="store_true")
    alphafold.add_argument("--output-root", type=Path, default=Path("runs"))

    lookup = sub.add_parser(
        "lookup",
        help=(
            "look up an identifier on a lookup-capable source "
            "(mediadive, straininfo, interpro, openalex, pubchem, chembl, chebi, "
            "checklistbank, alphafold-db, huggingface-hub)"
        ),
    )
    lookup.add_argument("source_id")
    lookup.add_argument("identifier")
    lookup.add_argument("--limit", type=int, default=10)
    lookup.add_argument("--commercial-safe", action="store_true")
    lookup.add_argument("--output-root", type=Path, default=Path("runs"))

    fetch = sub.add_parser("fetch", help="Wave 2: declarative, checksum-verified versioned dataset downloads")
    fetch_sub = fetch.add_subparsers(dest="fetch_command", required=True)
    fetch_list = fetch_sub.add_parser("list", help="list curated versioned download recipes")
    fetch_list.add_argument("--commercial-safe", action="store_true")
    fetch_list.add_argument("--json", action="store_true")
    fetch_show = fetch_sub.add_parser("show", help="show one download recipe")
    fetch_show.add_argument("recipe_id")
    fetch_run = fetch_sub.add_parser("run", help="download a pinned release artifact with byte ceiling and SHA-256")
    fetch_run.add_argument("recipe_id")
    fetch_run.add_argument("--output-dir", type=Path, default=Path("data/raw"))
    fetch_run.add_argument("--max-bytes", type=int, default=None)
    fetch_run.add_argument("--allow-unverified-license", action="store_true")
    fetch_run.add_argument("--commercial-safe", action="store_true")
    fetch_run.add_argument("--no-resume", action="store_true")

    crosswalk = sub.add_parser("crosswalk", help="Wave 3: explicit SSSOM taxonomy crosswalks and conflict reports")
    cw_sub = crosswalk.add_subparsers(dest="crosswalk_command", required=True)
    cw_build = cw_sub.add_parser("build", help="build candidate SSSOM TSV and conflict report from a run directory")
    cw_build.add_argument("run_dir", type=Path)
    cw_build.add_argument("--output-dir", type=Path, default=None)
    cw_val = cw_sub.add_parser("validate", help="validate an SSSOM TSV crosswalk against identity guardrails")
    cw_val.add_argument("sssom_path", type=Path)

    export = sub.add_parser("export", help="Wave 4: export analysis-ready FAIR views from a run directory")
    exp_sub = export.add_subparsers(dest="export_format", required=True)
    for fmt_name, help_text in (
        ("tabular", "materialize provenance-preserving records.csv and taxa.csv"),
        ("frictionless", "export validated Frictionless Data Package (datapackage.json + CSVs)"),
        ("rocrate", "export RO-Crate 1.1 JSON-LD descriptor (ro-crate-metadata.json)"),
        ("duckdb", "build local DuckDB database (and optional Parquet) from a run directory"),
    ):
        ep = exp_sub.add_parser(fmt_name, help=help_text)
        ep.add_argument("run_dir", type=Path)
        ep.add_argument("--output-dir", type=Path, default=None)
        if fmt_name == "duckdb":
            ep.add_argument("--parquet", action="store_true", help="also emit records.parquet and taxa.parquet")

    cite = sub.add_parser("cite", help="Wave 4: generate software, upstream source, DOI, and rights citations")
    cite.add_argument("run_dir", type=Path)
    cite.add_argument("--format", choices=["markdown", "bibtex", "csl-json"], default="markdown")
    cite.add_argument("--output", type=Path, default=None)
    cite.add_argument("--stdout", action="store_true", help="print citation report to stdout without writing a file")

    pack = sub.add_parser("pack", help="Wave 5: run declarative, fault-isolated multi-source domain packs")
    pack_sub = pack.add_subparsers(dest="pack_command", required=True)
    pack_list = pack_sub.add_parser("list", help="list configured domain packs")
    pack_list.add_argument("--organism", help="filter by organism group, e.g. fungi, yeast, bacteria, or archaea")
    pack_list.add_argument("--json", action="store_true")
    pack_show = pack_sub.add_parser("show", help="show one domain pack definition")
    pack_show.add_argument("pack_id")
    pack_exec = pack_sub.add_parser("run", help="execute a domain pack (resolve + collect + SSSOM crosswalk + cite)")
    pack_exec.add_argument("pack_id")
    pack_exec.add_argument("name", help="scientific name to resolve and collect across the pack")
    pack_exec.add_argument("--limit", type=int, default=10)
    pack_exec.add_argument(
        "--gbif-kingdom",
        choices=["Fungi", "Bacteria", "Archaea"],
        default=None,
        help="override pack default GBIF kingdom (scopes GBIF only)",
    )
    pack_exec.add_argument("--commercial-safe", action="store_true")
    pack_exec.add_argument("--output-root", type=Path, default=Path("runs"))
    pack_exec.add_argument(
        "--strict",
        action="store_true",
        help="exit with code 2 if any optional upstream source errors (default isolates partial outages)",
    )

    models_cmd = sub.add_parser(
        "models",
        help="inspect revision-pinned Hugging Face biological foundation models and datasets (zero weights downloaded)",
    )
    models_sub = models_cmd.add_subparsers(dest="models_command", required=True)
    m_list = models_sub.add_parser("list", help="list curated biological foundation models and datasets")
    m_list.add_argument("--organism", help="filter by organism group, e.g. fungi, yeast, bacteria, or archaea")
    m_list.add_argument("--pack", help="filter by domain pack ID, e.g. mycorrhizal-ecology or natural-products")
    m_list.add_argument("--modality", help="filter by modality, e.g. genomics, barcoding, images, metabolomics")
    m_list.add_argument("--commercial-safe", action="store_true")
    m_list.add_argument("--json", action="store_true")
    m_show = models_sub.add_parser("show", help="show one curated model registry entry")
    m_show.add_argument("model_id")
    m_insp = models_sub.add_parser(
        "inspect",
        help="query Hugging Face Hub API for exact revision SHA, LFS SHA-256 digests, and license metadata",
    )
    m_insp.add_argument("model_or_repo", help="curated model ID (e.g. bioclip-2) or '<owner>/<repo>'")
    m_insp.add_argument(
        "--latest",
        action="store_true",
        help="query upstream HEAD instead of the registry's pinned_revision SHA",
    )
    m_insp.add_argument("--commercial-safe", action="store_true")
    m_insp.add_argument("--output-root", type=Path, default=Path("runs"))

    verify_cmd = sub.add_parser(
        "verify",
        help="offline cryptographic SHA-256, JSON Schema, SSSOM, and rights audit for a run, fetch, or pack bundle",
    )
    verify_cmd.add_argument("target_dir", type=Path)
    verify_cmd.add_argument(
        "--commercial-safe",
        action="store_true",
        help="also verify that every executed source and record meets commercial-safe license criteria",
    )
    verify_cmd.add_argument("--json", action="store_true")

    vars_cmd = sub.add_parser(
        "variables",
        help=(
            "generate or consolidate human- and machine-readable .txt variable, column, and schema migration "
            "manifests across run/fetch/pack/export bundles, SQLite/DuckDB databases, or flatfiles"
        ),
    )
    vars_cmd.add_argument("targets", nargs="+", type=Path, help="one or more directories, databases, or dataset files")
    vars_cmd.add_argument("--output", type=Path, default=None, help="optional output .txt path")
    vars_cmd.add_argument("--json", action="store_true", help="emit summary metadata as JSON")

    feeds_cmd = sub.add_parser(
        "feeds",
        help="incremental RSS 2.0, Atom 1.0, and REST delta crawler with ETag/seen_ids checkpoints",
    )
    feeds_sub = feeds_cmd.add_subparsers(dest="feeds_command", required=True)
    f_list = feeds_sub.add_parser("list", help="list curated zero-auth live feeds")
    f_list.add_argument("--organism", help="filter by organism group, e.g. fungi, yeast, bacteria, or archaea")
    f_list.add_argument("--commercial-safe", action="store_true")
    f_list.add_argument("--json", action="store_true")
    f_show = feeds_sub.add_parser("show", help="show one live feed specification")
    f_show.add_argument("feed_id")
    f_crawl = feeds_sub.add_parser(
        "crawl",
        help="crawl curated feeds, ad-hoc RSS/Atom URLs, or dynamic topic delta APIs",
    )
    f_crawl.add_argument("feeds", nargs="?", default=None, help="comma-separated feed IDs")
    f_crawl.add_argument("--all", action="store_true", help="crawl all configured feeds")
    f_crawl.add_argument("--url", action="append", dest="urls", default=[], help="ad-hoc RSS/Atom feed URL")
    f_crawl.add_argument("--topic", default=None, help="dynamic topic query for REST delta APIs")
    f_crawl.add_argument("--since", default=None, help="incremental start date (YYYY-MM-DD)")
    f_crawl.add_argument("--limit", type=int, default=25, help="max items per feed (1-100)")
    f_crawl.add_argument("--checkpoint-file", type=Path, default=Path("runs/feeds/feed_checkpoints.json"))
    f_crawl.add_argument("--reset-checkpoint", action="store_true")
    f_crawl.add_argument("--warehouse", type=Path, default=None, help="optional PharmaWarehouse SQLite path")
    f_crawl.add_argument("--output-root", type=Path, default=Path("runs/feeds"))
    f_crawl.add_argument("--commercial-safe", action="store_true")
    f_crawl.add_argument("--json", action="store_true")

    migrate_cmd = sub.add_parser(
        "migrate",
        help="consolidate runs and SQLite warehouses into SQLite, CSV, PostgreSQL+pgvector, and DuckDB/Parquet",
    )
    migrate_cmd.add_argument(
        "targets", nargs="+", type=Path, help="run directories, pack directories, or .sqlite files"
    )
    migrate_cmd.add_argument("--output-dir", type=Path, required=True, help="output directory for migration bundle")
    migrate_cmd.add_argument("--dialect", choices=["all", "postgres", "duckdb", "sqlite"], default="all")
    migrate_cmd.add_argument("--embedding-dim", type=int, default=768)
    migrate_cmd.add_argument("--json", action="store_true")

    mcp_cmd = sub.add_parser("mcp", help="run Model Context Protocol (MCP) JSON-RPC 2.0 server over stdio")
    mcp_cmd.add_argument(
        "--compact",
        action="store_true",
        help="expose progressive two-tool discovery (search_tools + call_tool) for low-context agent sessions",
    )

    pharma_cmd = sub.add_parser(
        "pharma",
        help=(
            "fungal & bacterial pharmaceutical research intelligence "
            "(bitemporal warehouse, PICOTS, FDA eCTD, 7D Bayes)"
        ),
    )
    pharma_sub = pharma_cmd.add_subparsers(dest="pharma_command", required=True)

    p_res = pharma_sub.add_parser("resolve", help="deterministically resolve a pharmaceutical, code, or brand identity")
    p_res.add_argument("query", help="drug name, brand (e.g. Vowst, Rezzayo), dev code (SER-109), RxCUI, or ChEMBL ID")
    p_res.add_argument(
        "--live",
        action="store_true",
        help="dynamically resolve uncataloged drugs via RxNorm, ChEMBL, PubChem, and openFDA",
    )
    p_res.add_argument("--json", action="store_true")

    p_inv = pharma_sub.add_parser(
        "investigate",
        help="execute the bounded 22-step research lifecycle with temporal cutoff and 7D Bayesian confidence",
    )
    p_inv.add_argument("query", help="pharmaceutical query, code, or canonical drug ID")
    p_inv.add_argument("--indication", default=None, help="override target clinical indication")
    p_inv.add_argument("--cutoff", default=None, help="point-in-time historical cutoff date (YYYY-MM-DD)")
    p_inv.add_argument("--limit", type=int, default=8, help="max records per live clinical/FDA connector")
    p_inv.add_argument(
        "--offline", action="store_true", help="skip live HTTP queries and analyze cached warehouse data"
    )
    p_inv.add_argument("--commercial-safe", action="store_true")
    p_inv.add_argument("--warehouse", type=Path, default=Path("runs/pharma/warehouse.sqlite"))
    p_inv.add_argument("--output-dir", type=Path, default=Path("runs/pharma"))
    p_inv.add_argument("--dashboard", type=Path, default=None, help="optional output HTML path for 6-view explorer")
    p_inv.add_argument("--json", action="store_true")

    p_bench = pharma_sub.add_parser(
        "benchmark",
        help="run the 13-program Fungal & Bacterial Pharmaceutical Benchmark Suite (Section 20)",
    )
    p_bench.add_argument("--programs", default=None, help="comma-separated subset of benchmark drug_ids")
    p_bench.add_argument("--limit", type=int, default=5)
    p_bench.add_argument("--cutoff", default=None, help="historical cutoff date (YYYY-MM-DD)")
    p_bench.add_argument("--offline", action="store_true")
    p_bench.add_argument("--warehouse", type=Path, default=Path("runs/pharma-benchmark/warehouse.sqlite"))
    p_bench.add_argument("--output", type=Path, default=Path("runs/pharma-benchmark/benchmark_report.json"))
    p_bench.add_argument("--dashboard", type=Path, default=None)

    p_roles = pharma_sub.add_parser("roles", help="list all 19 specialist role contracts and escalation conditions")
    p_roles.add_argument("--json", action="store_true")

    p_hw = pharma_sub.add_parser("hardware", help="probe local CPU/RAM/GPU resources and self-hosted medical AI models")
    p_hw.add_argument("--allow-gated", action="store_true", help="include optional custom-license gated models")
    p_hw.add_argument("--json", action="store_true")

    p_dash = pharma_sub.add_parser(
        "dashboard", help="render self-contained 6-view HTML pharmaceutical evidence explorer"
    )
    p_dash.add_argument("warehouse", type=Path)
    p_dash.add_argument("--output", type=Path, default=Path("runs/pharma/dashboard.html"))

    p_aact = pharma_sub.add_parser(
        "import-aact",
        help="bulk-load an AACT pipe-delimited .zip or directory snapshot into PharmaWarehouse with bitemporal cutoff",
    )
    p_aact.add_argument("snapshot_path", type=Path, help="path to AACT .zip archive or extracted directory")
    p_aact.add_argument("--warehouse", type=Path, default=Path("runs/pharma/warehouse.sqlite"))
    p_aact.add_argument("--drug", default=None, help="optional drug/code/brand filter (default imports all studies)")
    p_aact.add_argument("--nct-ids", default=None, help="optional comma-separated NCT ID filter")
    p_aact.add_argument("--cutoff", default=None, help="optional historical cutoff date (YYYY-MM-DD)")
    p_aact.add_argument("--max-studies", type=int, default=None, help="optional ceiling on matched studies imported")
    p_aact.add_argument("--json", action="store_true")

    p_ob = pharma_sub.add_parser(
        "import-orange-book",
        help="bulk-load an FDA Orange Book tilde-delimited .zip or directory snapshot into PharmaWarehouse",
    )
    p_ob.add_argument("snapshot_path", type=Path, help="path to Orange Book .zip archive or extracted directory")
    p_ob.add_argument("--warehouse", type=Path, default=Path("runs/pharma/warehouse.sqlite"))
    p_ob.add_argument("--drug", default=None, help="optional drug/brand/NDA filter")
    p_ob.add_argument("--cutoff", default=None, help="optional historical cutoff date (YYYY-MM-DD)")
    p_ob.add_argument("--max-products", type=int, default=None, help="optional ceiling on matched products imported")
    p_ob.add_argument("--json", action="store_true")

    return parser


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "sources":
        if args.source_command == "list":
            selected = [
                source
                for source in load_sources().values()
                if (not args.modality or args.modality in source.modalities)
                and (not args.organism or args.organism in source.organism_groups)
                and (not args.connector or args.connector == source.connector)
                and (not args.commercial_safe or supports_commercial_safe_execution(source)[0])
            ]
            _print_sources(selected, args.json)
            return 0
        if args.source_command == "show":
            print(get_source(args.source_id).model_dump_json(indent=2))
            return 0
        sources = load_sources()
        from fungis_bio_break.connectors.factory import CONNECTORS

        executable = {s.id for s in sources.values() if s.connector in {"live", "lookup"}}
        missing = executable - set(CONNECTORS)
        undeclared = set(CONNECTORS) - executable
        if missing or undeclared:
            print(f"Registry/connector mismatch: missing={sorted(missing)}, undeclared={sorted(undeclared)}")
            return 1
        recipes = load_recipes()
        packs = load_packs()
        models = load_models()
        from fungis_bio_break.feeds import load_feeds

        feeds = load_feeds()
        print(
            f"OK: {len(sources)} sources; {len(CONNECTORS)} executable connectors; "
            f"{len(recipes)} download recipes; {len(packs)} domain packs; {len(models)} foundation models; "
            f"{len(feeds)} live feeds"
        )
        return 0

    if args.command == "fetch":
        if args.fetch_command == "list":
            recipes_list = [
                r for r in load_recipes().values() if not args.commercial_safe or assess_recipe_commercial_safety(r)[0]
            ]
            _print_recipes(recipes_list, args.json)
            return 0
        if args.fetch_command == "show":
            print(get_recipe(args.recipe_id).model_dump_json(indent=2))
            return 0
        target_dir, manifest = fetch_recipe(
            args.recipe_id,
            output_dir=args.output_dir,
            max_bytes=args.max_bytes,
            allow_unverified_license=args.allow_unverified_license,
            commercial_safe=args.commercial_safe,
            resume=not args.no_resume,
        )
        print(f"Recipe: {manifest.recipe_id} ({manifest.status})")
        print(f"File: {target_dir / manifest.local_file} ({manifest.bytes} bytes)")
        print(f"SHA-256: {manifest.sha256}")
        return 0

    if args.command == "crosswalk":
        if args.crosswalk_command == "build":
            sssom_path, conflicts_path, report = build_crosswalk(args.run_dir, output_dir=args.output_dir)
            print(f"SSSOM: {sssom_path} ({report.mapping_count} candidate mappings)")
            print(f"Conflicts: {conflicts_path} ({report.conflict_count} conflicts flagged)")
            return 0
        ok, errors, mappings = validate_sssom_tsv(args.sssom_path)
        if not ok:
            for err in errors:
                print(f"ERROR: {err}")
            return 1
        print(f"OK: {len(mappings)} validated SSSOM mappings in {args.sssom_path}")
        return 0

    if args.command == "export":
        if args.export_format == "tabular":
            rec_csv, tax_csv, counts = export_tabular(args.run_dir, output_dir=args.output_dir)
            print(f"Tabular export: {rec_csv} ({counts['records']} records), {tax_csv} ({counts['taxa']} taxa)")
            return 0
        if args.export_format == "frictionless":
            pkg = export_frictionless(args.run_dir, output_dir=args.output_dir)
            print(f"Frictionless package: {pkg}")
            return 0
        if args.export_format == "rocrate":
            crate = export_rocrate(args.run_dir, output_dir=args.output_dir)
            print(f"RO-Crate metadata: {crate}")
            return 0
        outputs = export_duckdb(args.run_dir, output_dir=args.output_dir, write_parquet=args.parquet)
        print(json.dumps(outputs, indent=2))
        return 0

    if args.command == "cite":
        if args.stdout:
            from fungis_bio_break.citations import build_citation_bundle, render_citations

            print(render_citations(build_citation_bundle(args.run_dir), fmt=args.format), end="")
            return 0
        dest, _ = write_citations(args.run_dir, fmt=args.format, output_path=args.output)
        print(f"Citations written: {dest}")
        return 0

    if args.command == "pack":
        if args.pack_command == "list":
            selected_packs = [
                p for p in load_packs().values() if (not args.organism or args.organism in p.organism_groups)
            ]
            _print_packs(selected_packs, args.json)
            return 0
        if args.pack_command == "show":
            print(get_pack(args.pack_id).model_dump_json(indent=2))
            return 0
        pack_dir, pack_manifest = run_pack(
            args.pack_id,
            args.name,
            limit=args.limit,
            output_root=args.output_root,
            gbif_kingdom=args.gbif_kingdom,
            commercial_safe=args.commercial_safe,
        )
        _print_pack_run(pack_dir, pack_manifest)
        all_statuses = [*pack_manifest.resolve_statuses, *pack_manifest.collect_statuses]
        if args.strict and pack_manifest.degraded_sources:
            return 2
        if all_statuses and all(st.status == "error" for st in all_statuses):
            return 2
        return 0

    if args.command == "models":
        if args.models_command == "list":
            selected_models = [
                m
                for m in load_models().values()
                if (not args.organism or args.organism in m.organism_groups)
                and (not args.pack or args.pack in m.domain_packs)
                and (not args.modality or args.modality == m.modality)
                and (not args.commercial_safe or m.commercial_safe)
            ]
            _print_models(selected_models, args.json)
            return 0
        if args.models_command == "show":
            print(get_model(args.model_id).model_dump_json(indent=2))
            return 0
        run_dir, manifest, spec = inspect_model(
            args.model_or_repo,
            use_pinned=not args.latest,
            commercial_safe=args.commercial_safe,
            output_root=args.output_root,
        )
        if spec is not None:
            print(f"Curated Model: {spec.id} ({spec.title})")
        _print_run(run_dir, manifest)
        if any(status.status == "error" for status in manifest.statuses):
            return 2
        return 0

    if args.command == "verify":
        report = verify_artifact_dir(args.target_dir, require_commercial_safe=args.commercial_safe)
        if args.json:
            print(report.model_dump_json(indent=2))
        else:
            verdict = "VERIFIED" if report.verified else "FAILED"
            print(
                f"{verdict}: {report.artifact_type} bundle at {report.target_path} "
                f"(SHA-256 files={report.sha256_verified_files}, records={report.record_count}, "
                f"SSSOM mappings={report.sssom_mappings_checked})"
            )
            for err in report.errors:
                print(f"  ERROR: {err}")
            for warn in report.warnings:
                print(f"  WARN: {warn}")
        return 0 if report.verified else 1

    if args.command == "variables":
        from fungis_bio_break.schema_manifest import generate_variables_manifest

        dest, summary = generate_variables_manifest(args.targets, output_path=args.output)
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            print(
                f"Variables manifest written: {dest} "
                f"({summary['tables_or_entities']} tables/entities, "
                f"{summary['variables_or_columns']} variables/columns)"
            )
        return 0

    if args.command == "feeds":
        from datetime import date as _date

        from fungis_bio_break.feeds import crawl_feeds, get_feed, load_feeds
        from fungis_bio_break.pharma.warehouse import PharmaWarehouse

        if args.feeds_command == "list":
            selected_feeds = [
                f
                for f in load_feeds().values()
                if (not args.organism or args.organism in f.organism_groups)
                and (not args.commercial_safe or supports_commercial_safe_execution(get_source(f.source_id))[0])
            ]
            _print_feeds(selected_feeds, args.json)
            return 0
        if args.feeds_command == "show":
            print(get_feed(args.feed_id).model_dump_json(indent=2))
            return 0
        feed_ids = _split_sources(args.feeds) if args.feeds else None
        since_val = _date.fromisoformat(args.since) if args.since else None
        crawl_kwargs: dict[str, Any] = {
            "all_feeds": args.all,
            "custom_urls": args.urls or None,
            "topic": args.topic,
            "since": since_val,
            "limit": args.limit,
            "checkpoint_file": args.checkpoint_file,
            "reset_checkpoint": args.reset_checkpoint,
            "output_root": args.output_root,
            "commercial_safe": args.commercial_safe,
        }
        if args.warehouse:
            with PharmaWarehouse(args.warehouse) as wh:
                run_dir, crawl_rep = crawl_feeds(feed_ids, warehouse=wh, **crawl_kwargs)
        else:
            run_dir, crawl_rep = crawl_feeds(feed_ids, **crawl_kwargs)
        if args.json:
            print(crawl_rep.model_dump_json(indent=2))
            return 0
        print(
            f"Feed crawl complete: {crawl_rep.run_id} | new={crawl_rep.total_new_records} "
            f"| skipped_seen={crawl_rep.total_skipped_seen} "
            f"| warehouse_ingested={crawl_rep.warehouse_ingested_records}"
        )
        for fst in crawl_rep.statuses:
            detail = f" — {fst.message}" if fst.message else ""
            print(
                f"  {fst.feed_id}: {fst.status} "
                f"(fetched={fst.fetched_items}, new={fst.new_items}, skipped={fst.skipped_seen}){detail}"
            )
        print(f"Output: {run_dir}")
        if crawl_rep.statuses and all(s.status == "error" for s in crawl_rep.statuses):
            return 2
        return 0

    if args.command == "migrate":
        from fungis_bio_break.migrate import compile_migration_bundle

        mig_rep = compile_migration_bundle(
            args.targets,
            output_dir=args.output_dir,
            dialect=args.dialect,
            embedding_dim=args.embedding_dim,
        )
        if args.json:
            print(mig_rep.model_dump_json(indent=2))
            return 0
        print(
            f"Migration bundle compiled: {args.output_dir} | "
            f"sqlite_merged={mig_rep.sqlite_sources_merged} | runs_merged={mig_rep.run_bundles_merged} | "
            f"tables={len(mig_rep.tables)} | rows={mig_rep.total_rows} | "
            f"fk_violations={mig_rep.foreign_key_violations}"
        )
        print(f"SQLite: {mig_rep.consolidated_sqlite}")
        if mig_rep.postgres_schema_sql:
            print(f"PostgreSQL DDL: {mig_rep.postgres_schema_sql}")
        if mig_rep.duckdb_path:
            print(f"DuckDB: {mig_rep.duckdb_path}")
        print(f"Variables manifest: {mig_rep.variables_manifest_txt}")
        return 0 if mig_rep.foreign_key_violations == 0 else 1

    if args.command == "mcp":
        return serve_stdio(compact=args.compact)

    if args.command == "pharma":
        return _run_pharma_cli(args)

    operation = {"collect": "collect_taxon", "resolve": "resolve"}.get(args.command, "lookup")
    options: dict[str, Any] = {}
    if args.commercial_safe:
        options["commercial_safe"] = True
    if args.command == "compound":
        sources, identifier = ["pubchem"], args.identifier
        options["compound_namespace"] = args.namespace
    elif args.command == "alphafold":
        sources, identifier = ["alphafold-db"], args.accession
    elif args.command == "lookup":
        sources, identifier = [args.source_id], args.identifier
    else:
        sources, identifier = _split_sources(args.sources), args.name
        options["gbif_kingdom"] = args.gbif_kingdom
    run_dir, manifest = execute(
        operation,
        sources,
        identifier,
        limit=args.limit,
        output_root=args.output_root,
        options=options,
    )
    _print_run(run_dir, manifest)
    if any(status.status == "error" for status in manifest.statuses):
        return 2
    return 0


def _run_pharma_cli(args: argparse.Namespace) -> int:
    from datetime import date as _date

    from fungis_bio_break.pharma.ai_runtime import SequentialModelManager, probe_hardware
    from fungis_bio_break.pharma.dashboard import render_pharma_dashboard
    from fungis_bio_break.pharma.resolution import PharmaceuticalEntityResolver
    from fungis_bio_break.pharma.roles import REQUIRED_19_ROLES
    from fungis_bio_break.pharma.warehouse import PharmaWarehouse
    from fungis_bio_break.pharma.workflow import run_microbial_benchmark_suite, run_research_lifecycle

    cmd = args.pharma_command
    if cmd == "resolve":
        drug, ambiguous = PharmaceuticalEntityResolver().resolve_drug(args.query, resolve_live=args.live)
        if args.json:
            print(
                json.dumps(
                    {
                        "drug": drug.model_dump(mode="json"),
                        "ambiguous_candidates": [a.model_dump(mode="json") for a in ambiguous],
                    },
                    indent=2,
                )
            )
            return 0
        print(f"Canonical Drug: {drug.canonical_name} ({drug.drug_id})")
        print(f"Method: {drug.resolution_method} (confidence={drug.resolution_confidence})")
        print(f"RxCUI: {drug.rxcui or 'n/a'} | ChEMBL: {drug.chembl_id or 'n/a'} | InChIKey: {drug.inchikey or 'n/a'}")
        if drug.microbial_origins:
            orig = drug.microbial_origins[0]
            print(f"Microbial Origin: {orig.organism_name} ({orig.organism_group}, {orig.modality})")
        if ambiguous:
            print(f"Ambiguous candidates queued for review: {len(ambiguous)}")
        return 0

    if cmd == "roles":
        if args.json:
            print(json.dumps([r.model_dump(mode="json") for r in REQUIRED_19_ROLES], indent=2))
            return 0
        print(f"{'ROLE ID':<42} {'POD':<32} TITLE")
        for role in REQUIRED_19_ROLES:
            print(f"{role.role_id:<42} {role.pod:<32} {role.title}")
        return 0

    if cmd == "hardware":
        hw = probe_hardware()
        mgr = SequentialModelManager(permissive_only=not args.allow_gated, allow_optional_gated=args.allow_gated)
        eligible = mgr.eligible_medical_models()
        if args.json:
            print(
                json.dumps(
                    {
                        "hardware": hw.model_dump(mode="json"),
                        "eligible_medical_models": [m.model_dump(mode="json") for m in eligible],
                    },
                    indent=2,
                )
            )
            return 0
        print(
            f"Hardware: {hw.cpu_count} vCPU | {hw.total_ram_mib} MiB RAM "
            f"(avail {hw.available_ram_mib} MiB) | GPU={hw.gpu_available} | Mode={hw.recommended_execution_mode}"
        )
        print(f"Eligible self-hosted medical models ({len(eligible)}):")
        for m in eligible:
            print(f"  - {m.id:<30} [{m.runtime_tier}] {m.hf_repo_id}@{m.pinned_revision[:10]} ({m.license})")
        return 0

    if cmd == "dashboard":
        with PharmaWarehouse(args.warehouse) as wh:
            out_path = render_pharma_dashboard(wh, args.output)
        print(f"Dashboard rendered: {out_path}")
        return 0

    if cmd == "import-aact":
        from fungis_bio_break.pharma.aact_loader import import_aact_snapshot

        cutoff_val = _date.fromisoformat(args.cutoff) if args.cutoff else None
        nct_filter = _split_sources(args.nct_ids) if args.nct_ids else None
        with PharmaWarehouse(args.warehouse) as wh:
            aact_rep = import_aact_snapshot(
                args.snapshot_path,
                wh,
                drug_query=args.drug,
                nct_ids=nct_filter,
                prediction_cutoff=cutoff_val,
                max_studies=args.max_studies,
            )
        if args.json:
            print(aact_rep.model_dump_json(indent=2))
            return 0
        print(
            f"AACT import complete: {aact_rep.studies_ingested}/{aact_rep.studies_scanned} studies ingested "
            f"across {aact_rep.drugs_resolved} resolved drug(s) "
            f"(clinical_observations={aact_rep.clinical_observations_total}, "
            f"temporal_leakage_filtered={aact_rep.temporal_leakage_findings})"
        )
        print(f"Source variables manifest: {aact_rep.source_variables_manifest}")
        if aact_rep.warehouse_variables_manifest:
            print(f"Warehouse variables manifest: {aact_rep.warehouse_variables_manifest}")
        return 0

    if cmd == "import-orange-book":
        from fungis_bio_break.pharma.orange_book import import_orange_book_snapshot

        cutoff_val = _date.fromisoformat(args.cutoff) if args.cutoff else None
        with PharmaWarehouse(args.warehouse) as wh:
            ob_rep = import_orange_book_snapshot(
                args.snapshot_path,
                wh,
                drug_query=args.drug,
                prediction_cutoff=cutoff_val,
                max_products=args.max_products,
            )
        if args.json:
            print(ob_rep.model_dump_json(indent=2))
            return 0
        print(
            f"Orange Book import complete: {ob_rep.products_ingested}/{ob_rep.products_scanned} products ingested "
            f"across {ob_rep.drugs_resolved} resolved drug(s) "
            f"(patents_linked={ob_rep.patents_linked}, exclusivities_linked={ob_rep.exclusivities_linked}, "
            f"temporal_leakage_filtered={ob_rep.temporal_leakage_findings})"
        )
        print(f"Source variables manifest: {ob_rep.source_variables_manifest}")
        if ob_rep.warehouse_variables_manifest:
            print(f"Warehouse variables manifest: {ob_rep.warehouse_variables_manifest}")
        return 0

    if cmd == "investigate":
        cutoff_val = _date.fromisoformat(args.cutoff) if args.cutoff else None
        with PharmaWarehouse(args.warehouse) as wh:
            report = run_research_lifecycle(
                args.query,
                warehouse=wh,
                indication=args.indication,
                prediction_cutoff=cutoff_val,
                collect_live=not args.offline,
                limit=args.limit,
                commercial_safe=args.commercial_safe,
                output_root=args.output_dir,
            )
            if args.dashboard:
                render_pharma_dashboard(wh, args.dashboard)
        if args.json:
            print(report.model_dump_json(indent=2))
            return 0
        codes = [c for o in report.outcomes for c in o.codes]
        ep_mean = report.confidence.clinical_endpoint_success_prob.posterior_mean
        reg_mean = report.confidence.regulatory_outcome_prob.posterior_mean
        print(f"Session: {report.session_id} ({report.canonical_drug.canonical_name} / {report.drug_id})")
        print(
            f"Cutoff: {report.prediction_cutoff} | Records: {report.evidence_record_count} "
            f"| Studies: {report.deduplicated_study_count}"
        )
        print(f"Outcome Codes: {', '.join(codes)} | Adversarial Challenges: {len(report.challenges)}")
        print(f"7D Bayes Endpoint Mean: {ep_mean} | Regulatory Mean: {reg_mean}")
        if args.dashboard:
            print(f"Dashboard: {args.dashboard}")
        return 0

    cutoff_val = _date.fromisoformat(args.cutoff) if args.cutoff else None
    prog_ids = _split_sources(args.programs) if args.programs else None
    with PharmaWarehouse(args.warehouse) as wh:
        bench_report = run_microbial_benchmark_suite(
            wh,
            program_ids=prog_ids,
            collect_live=not args.offline,
            limit_per_source=args.limit,
            cutoff=cutoff_val,
            output_root=args.output.parent / "runs",
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(bench_report, indent=2) + "\n", encoding="utf-8")
        if args.dashboard:
            render_pharma_dashboard(wh, args.dashboard)
    print(
        f"Benchmark complete: {bench_report['program_count']} programs | "
        f"zero_missing_as_failure={bench_report['zero_missing_classified_as_failure']} | "
        f"zero_temporal_leakage={bench_report['zero_temporal_leakage_after_filter']}"
    )
    print(f"Report: {args.output}")
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
