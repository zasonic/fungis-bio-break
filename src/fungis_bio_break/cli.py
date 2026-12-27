"""Command-line interface for Fungi's Bio Break."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fungis_bio_break import __version__
from fungis_bio_break.citations import write_citations
from fungis_bio_break.crosswalk import build_crosswalk, validate_sssom_tsv
from fungis_bio_break.export import export_duckdb, export_frictionless, export_rocrate, export_tabular
from fungis_bio_break.fetch import fetch_recipe, get_recipe, load_recipes
from fungis_bio_break.mcp_server import serve_stdio
from fungis_bio_break.registry import get_source, load_sources
from fungis_bio_break.runner import execute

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


def _print_run(run_dir: Path, manifest) -> None:
    print(f"Run: {manifest.run_id}")
    for status in manifest.statuses:
        detail = f" — {status.message}" if status.message else ""
        print(f"  {status.source}: {status.status} ({status.record_count} records){detail}")
    print(f"Records: {manifest.record_count}")
    print(f"Output: {run_dir}")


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
    collect.add_argument("--output-root", type=Path, default=Path("runs"))

    compound = sub.add_parser("compound", help="look up PubChem compound properties; no organism origin inferred")
    compound.add_argument("identifier", help="compound name or synonym (CID/InChIKey namespaces are not supported)")
    compound.add_argument("--limit", type=int, default=10)
    compound.add_argument("--output-root", type=Path, default=Path("runs"))

    alphafold = sub.add_parser("alphafold", help="look up an AlphaFold DB model by UniProt accession")
    alphafold.add_argument("accession")
    alphafold.add_argument("--limit", type=int, default=10)
    alphafold.add_argument("--output-root", type=Path, default=Path("runs"))

    lookup = sub.add_parser(
        "lookup",
        help=(
            "look up an identifier on a lookup-capable source "
            "(mediadive, straininfo, interpro, openalex, pubchem, alphafold-db)"
        ),
    )
    lookup.add_argument("source_id")
    lookup.add_argument("identifier")
    lookup.add_argument("--limit", type=int, default=10)
    lookup.add_argument("--output-root", type=Path, default=Path("runs"))

    fetch = sub.add_parser("fetch", help="Wave 2: declarative, checksum-verified versioned dataset downloads")
    fetch_sub = fetch.add_subparsers(dest="fetch_command", required=True)
    fetch_list = fetch_sub.add_parser("list", help="list curated versioned download recipes")
    fetch_list.add_argument("--json", action="store_true")
    fetch_show = fetch_sub.add_parser("show", help="show one download recipe")
    fetch_show.add_argument("recipe_id")
    fetch_run = fetch_sub.add_parser("run", help="download a pinned release artifact with byte ceiling and SHA-256")
    fetch_run.add_argument("recipe_id")
    fetch_run.add_argument("--output-dir", type=Path, default=Path("data/raw"))
    fetch_run.add_argument("--max-bytes", type=int, default=None)
    fetch_run.add_argument("--allow-unverified-license", action="store_true")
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

    sub.add_parser("mcp", help="run Model Context Protocol (MCP) JSON-RPC 2.0 server over stdio")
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
        print(f"OK: {len(sources)} sources; {len(CONNECTORS)} executable connectors; {len(recipes)} download recipes")
        return 0

    if args.command == "fetch":
        if args.fetch_command == "list":
            _print_recipes(list(load_recipes().values()), args.json)
            return 0
        if args.fetch_command == "show":
            print(get_recipe(args.recipe_id).model_dump_json(indent=2))
            return 0
        target_dir, manifest = fetch_recipe(
            args.recipe_id,
            output_dir=args.output_dir,
            max_bytes=args.max_bytes,
            allow_unverified_license=args.allow_unverified_license,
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

    if args.command == "mcp":
        return serve_stdio()

    operation = {"collect": "collect_taxon", "resolve": "resolve"}.get(args.command, "lookup")
    if args.command == "compound":
        sources, identifier = ["pubchem"], args.identifier
    elif args.command == "alphafold":
        sources, identifier = ["alphafold-db"], args.accession
    elif args.command == "lookup":
        sources, identifier = [args.source_id], args.identifier
    else:
        sources, identifier = _split_sources(args.sources), args.name
    run_dir, manifest = execute(
        operation,
        sources,
        identifier,
        limit=args.limit,
        output_root=args.output_root,
        options={"gbif_kingdom": args.gbif_kingdom} if args.command in {"resolve", "collect"} else {},
    )
    _print_run(run_dir, manifest)
    if any(status.status == "error" for status in manifest.statuses):
        return 2
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
