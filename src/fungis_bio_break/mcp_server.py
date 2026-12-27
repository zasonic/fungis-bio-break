"""Model Context Protocol (MCP) stdio JSON-RPC 2.0 server for Fungi's Bio Break.

Exposes provenance-preserving atlas routing, bounded connector execution, declarative
domain packs, SSSOM crosswalk building, and citation reporting to AI research agents
without inventing biological links or dropping raw SHA-256 provenance.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from fungis_bio_break import __version__
from fungis_bio_break.citations import build_citation_bundle, render_citations
from fungis_bio_break.crosswalk import build_crosswalk
from fungis_bio_break.packs import load_packs, run_pack
from fungis_bio_break.registry import get_source, load_sources
from fungis_bio_break.runner import execute

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "sources_list",
        "description": (
            "List reviewed fungal, yeast, bacterial, and archaeal data resources from the Fungi's Bio Break atlas, "
            "optionally filtered by organism group, modality, or connector status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "organism": {
                    "type": "string",
                    "enum": ["fungi", "yeast", "bacteria", "archaea", "oomycetes", "viruses"],
                },
                "modality": {"type": "string"},
                "connector": {
                    "type": "string",
                    "enum": ["live", "lookup", "download-only", "registry-only"],
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "sources_show",
        "description": "Show full provenance, rights, identifier, and documentation metadata for one atlas source.",
        "inputSchema": {
            "type": "object",
            "properties": {"source_id": {"type": "string"}},
            "required": ["source_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "packs_list",
        "description": (
            "List Wave 5 declarative domain packs (mycorrhizal-ecology, clinical-famr, natural-products, "
            "yeast-systems, prokaryote-strains), optionally filtered by organism group."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "organism": {
                    "type": "string",
                    "enum": ["fungi", "yeast", "bacteria", "archaea"],
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "run_pack",
        "description": (
            "Execute a declarative domain pack (name resolution + multi-source collection + SSSOM crosswalk + "
            "citations) with fault isolation across optional upstream APIs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack_id": {"type": "string"},
                "name": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 300, "default": 10},
                "gbif_kingdom": {
                    "type": "string",
                    "enum": ["Fungi", "Bacteria", "Archaea"],
                },
                "output_root": {"type": "string", "default": "runs"},
            },
            "required": ["pack_id", "name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "resolve_taxon",
        "description": (
            "Resolve a scientific name across taxonomy sources without forcing cross-source consensus. "
            "gbif_kingdom scopes GBIF only (default Fungi)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "sources": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["gbif", "ncbi-taxonomy", "checklistbank", "global-names-verifier"],
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 300, "default": 10},
                "gbif_kingdom": {
                    "type": "string",
                    "enum": ["Fungi", "Bacteria", "Archaea"],
                    "default": "Fungi",
                },
                "output_root": {"type": "string", "default": "runs"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "collect_taxon",
        "description": (
            "Collect bounded, provenance-tracked assertions for a scientific name across executable live sources. "
            "Raw JSON bytes, SHA-256 hashes, and per-source completeness states are preserved."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "sources": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["gbif", "uniprot", "europe-pmc", "rcsb-pdb"],
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 300, "default": 10},
                "gbif_kingdom": {
                    "type": "string",
                    "enum": ["Fungi", "Bacteria", "Archaea"],
                    "default": "Fungi",
                },
                "output_root": {"type": "string", "default": "runs"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "lookup_identifier",
        "description": (
            "Look up a specific identifier on a lookup-capable source (pubchem, chembl, chebi, checklistbank, "
            "alphafold-db, mediadive, straininfo, interpro, openalex) without inferring unstated organism origin."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_id": {"type": "string"},
                "identifier": {"type": "string"},
                "compound_namespace": {
                    "type": "string",
                    "enum": ["auto", "name", "cid", "inchikey"],
                    "default": "auto",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 300, "default": 10},
                "output_root": {"type": "string", "default": "runs"},
            },
            "required": ["source_id", "identifier"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_crosswalk",
        "description": (
            "Generate candidate SSSOM TSV crosswalks and explicit conflict reports from a run directory. "
            "Never promotes lexical matches to skos:exactMatch."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"run_dir": {"type": "string"}},
            "required": ["run_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cite_run",
        "description": "Generate reproducible software, upstream source, DOI, and rights warnings for a run directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_dir": {"type": "string"},
                "format": {
                    "type": "string",
                    "enum": ["markdown", "bibtex", "csl-json"],
                    "default": "markdown",
                },
            },
            "required": ["run_dir"],
            "additionalProperties": False,
        },
    },
]


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "sources_list":
        organism = arguments.get("organism")
        modality = arguments.get("modality")
        connector = arguments.get("connector")
        selected = [
            s.model_dump(mode="json")
            for s in load_sources().values()
            if (not organism or organism in s.organism_groups)
            and (not modality or modality in s.modalities)
            and (not connector or connector == s.connector)
        ]
        return {"count": len(selected), "sources": selected}

    if name == "sources_show":
        return get_source(str(arguments["source_id"])).model_dump(mode="json")

    if name == "packs_list":
        organism = arguments.get("organism")
        packs = [
            p.model_dump(mode="json")
            for p in load_packs().values()
            if (not organism or organism in p.organism_groups)
        ]
        return {"count": len(packs), "packs": packs}

    if name == "run_pack":
        kingdom = arguments.get("gbif_kingdom")
        pack_dir, pack_manifest = run_pack(
            str(arguments["pack_id"]),
            str(arguments["name"]),
            limit=int(arguments.get("limit", 10)),
            output_root=Path(str(arguments.get("output_root", "runs"))),
            gbif_kingdom=str(kingdom) if kingdom else None,  # type: ignore[arg-type]
        )
        return {"pack_dir": str(pack_dir), "manifest": pack_manifest.model_dump(mode="json")}

    if name == "resolve_taxon":
        run_dir, manifest = execute(
            "resolve",
            list(arguments.get("sources") or ["gbif", "ncbi-taxonomy", "checklistbank", "global-names-verifier"]),
            str(arguments["name"]),
            limit=int(arguments.get("limit", 10)),
            output_root=Path(str(arguments.get("output_root", "runs"))),
            options={"gbif_kingdom": str(arguments.get("gbif_kingdom", "Fungi"))},
        )
        return {"run_dir": str(run_dir), "manifest": manifest.model_dump(mode="json")}

    if name == "collect_taxon":
        run_dir, manifest = execute(
            "collect_taxon",
            list(arguments.get("sources") or ["gbif", "uniprot", "europe-pmc", "rcsb-pdb"]),
            str(arguments["name"]),
            limit=int(arguments.get("limit", 10)),
            output_root=Path(str(arguments.get("output_root", "runs"))),
            options={"gbif_kingdom": str(arguments.get("gbif_kingdom", "Fungi"))},
        )
        return {"run_dir": str(run_dir), "manifest": manifest.model_dump(mode="json")}

    if name == "lookup_identifier":
        options: dict[str, Any] = {}
        if arguments.get("compound_namespace"):
            options["compound_namespace"] = str(arguments["compound_namespace"])
        run_dir, manifest = execute(
            "lookup",
            [str(arguments["source_id"])],
            str(arguments["identifier"]),
            limit=int(arguments.get("limit", 10)),
            output_root=Path(str(arguments.get("output_root", "runs"))),
            options=options,
        )
        return {"run_dir": str(run_dir), "manifest": manifest.model_dump(mode="json")}

    if name == "build_crosswalk":
        sssom_path, conflicts_path, report = build_crosswalk(Path(str(arguments["run_dir"])))
        return {
            "sssom_path": str(sssom_path),
            "conflicts_path": str(conflicts_path),
            "report": report.model_dump(mode="json"),
        }

    if name == "cite_run":
        bundle = build_citation_bundle(Path(str(arguments["run_dir"])))
        fmt = str(arguments.get("format", "markdown"))
        rendered = render_citations(bundle, fmt=fmt)  # type: ignore[arg-type]
        return {"format": fmt, "rendered": rendered, "bundle": bundle}

    raise ValueError(f"Unknown MCP tool '{name}'")


def handle_request(request: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 MCP message and return a response dict (or None for notifications)."""

    method = request.get("method")
    req_id = request.get("id")
    params = request.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fungis-bio-break", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        try:
            payload = _call_tool(str(tool_name), arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": f"{type(exc).__name__}: {exc}"})}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
    """Run newline-delimited JSON-RPC 2.0 MCP loop on stdio."""

    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            response: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
        else:
            response = handle_request(request)
        if response is not None:
            out_stream.write(json.dumps(response) + "\n")
            out_stream.flush()
    return 0
