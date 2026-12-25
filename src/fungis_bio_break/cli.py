"""Command-line interface for Fungi's Bio Break."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fungis_bio_break import __version__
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
    print(f"{'ID':<22} {'ACCESS':<10} {'AUTH':<9} {'CONNECTOR':<14} NAME")
    for source in sources:
        print(f"{source.id:<22} {source.access:<10} {source.auth:<9} {source.connector:<14} {source.name}")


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
        print(f"OK: {len(sources)} sources; {len(CONNECTORS)} executable connectors")
        return 0

    operation = {"collect": "collect_taxon", "resolve": "resolve"}.get(args.command, "lookup")
    if args.command == "compound":
        sources, identifier = ["pubchem"], args.identifier
    elif args.command == "alphafold":
        sources, identifier = ["alphafold-db"], args.accession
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
