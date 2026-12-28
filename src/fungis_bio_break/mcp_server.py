"""Model Context Protocol (MCP) stdio JSON-RPC 2.0 server for Fungi's Bio Break.

Exposes provenance-preserving atlas routing, bounded connector execution, declarative
domain packs, revision-pinned Hugging Face bio-models, SSSOM crosswalk building,
offline SHA-256 verification, commercial-safe license gating, and optional two-tool
progressive discovery (`--compact`) to AI research agents.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from fungis_bio_break import __version__
from fungis_bio_break.citations import build_citation_bundle, render_citations
from fungis_bio_break.crosswalk import build_crosswalk
from fungis_bio_break.models_hub import inspect_model, load_models
from fungis_bio_break.packs import load_packs, run_pack
from fungis_bio_break.registry import get_source, load_sources
from fungis_bio_break.rights import supports_commercial_safe_execution
from fungis_bio_break.runner import execute
from fungis_bio_break.verify import verify_artifact_dir

DEFAULT_PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_PROTOCOL_VERSIONS = frozenset({"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28"})

TOOLS: list[dict[str, Any]] = [
    {
        "name": "sources_list",
        "description": (
            "List reviewed fungal, yeast, bacterial, and archaeal data resources from the Fungi's Bio Break atlas, "
            "optionally filtered by organism group, modality, connector status, or commercial-safe execution."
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
                "commercial_safe": {"type": "boolean", "default": False},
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
            "citations) with fault isolation and optional --commercial-safe rights gating."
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
                "commercial_safe": {"type": "boolean", "default": False},
                "output_root": {"type": "string", "default": "runs"},
            },
            "required": ["pack_id", "name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "models_list",
        "description": (
            "List curated, revision-pinned Hugging Face biological foundation models and benchmark datasets "
            "across genomics, ITS barcoding, organismal vision, proteins/structures, and MS2 metabolomics."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "organism": {
                    "type": "string",
                    "enum": ["fungi", "yeast", "bacteria", "archaea"],
                },
                "pack_id": {"type": "string"},
                "modality": {"type": "string"},
                "commercial_safe": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_model",
        "description": (
            "Perform a zero-weight provenance lookup on Hugging Face Hub for a curated model ID or '<owner>/<repo>', "
            "capturing exact 40-char Git revision SHAs, LFS weight SHA-256 digests, and license tags."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_or_repo": {"type": "string"},
                "use_pinned": {"type": "boolean", "default": True},
                "commercial_safe": {"type": "boolean", "default": False},
                "output_root": {"type": "string", "default": "runs"},
            },
            "required": ["model_or_repo"],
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
                "commercial_safe": {"type": "boolean", "default": False},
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
                "commercial_safe": {"type": "boolean", "default": False},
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
            "alphafold-db, mediadive, straininfo, interpro, openalex, huggingface-hub) without inferring "
            "unstated organism origin."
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
                "commercial_safe": {"type": "boolean", "default": False},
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
        "name": "verify_artifact",
        "description": (
            "Audit a local run, fetch, or domain-pack directory offline by re-computing raw SHA-256 digests, "
            "validating Pydantic schemas, checking SSSOM crosswalk rules, and optionally verifying commercial-safe "
            "license compliance."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_dir": {"type": "string"},
                "commercial_safe": {"type": "boolean", "default": False},
            },
            "required": ["target_dir"],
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
    {
        "name": "pharma_resolve_drug",
        "description": (
            "Deterministically resolve a fungal or bacterial pharmaceutical name, brand (e.g. Vowst, Rezzayo), "
            "development code (e.g. SER-109, CD101), RxCUI, or ChEMBL ID to its canonical drug and microbial lineage. "
            "Set resolve_live=true to dynamically resolve uncataloged drugs via RxNorm, ChEMBL, PubChem, and openFDA."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "resolve_live": {"type": "boolean", "default": False},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pharma_investigate",
        "description": (
            "Run the bounded 22-step pharmaceutical research lifecycle with bitemporal cutoff enforcement, "
            "PICOTS extraction, FDA eCTD completeness, S01-F12-U05 outcome classification, adversarial challenge, "
            "and 7-dimension uncollapsed Bayesian confidence estimation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "indication": {"type": "string"},
                "cutoff": {"type": "string", "description": "Optional ISO date YYYY-MM-DD"},
                "collect_live": {"type": "boolean", "default": True},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 5},
                "commercial_safe": {"type": "boolean", "default": False},
                "warehouse_path": {"type": "string", "default": "runs/pharma/warehouse.sqlite"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pharma_roles_list",
        "description": (
            "List all 19 multidisciplinary engineering and pharmaceutical research specialist role contracts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "pharma_hardware_probe",
        "description": "Inspect local CPU/RAM/GPU capabilities and eligible self-hosted open-source medical AI models.",
        "inputSchema": {
            "type": "object",
            "properties": {"allow_optional_gated": {"type": "boolean", "default": False}},
            "additionalProperties": False,
        },
    },
    {
        "name": "export_variables_txt",
        "description": (
            "Generate or consolidate a .txt variable, column, type, key, and migration mapping dictionary "
            "across one or more pulled run/fetch/pack/export directories, SQLite/DuckDB databases, or flatfiles."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                },
                "output_path": {"type": "string"},
            },
            "required": ["targets"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pharma_import_aact",
        "description": (
            "Bulk-load an AACT pipe-delimited .zip or directory relational snapshot into PharmaWarehouse "
            "with bitemporal prediction_cutoff enforcement and automatic .txt variable manifest generation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot_path": {"type": "string"},
                "warehouse_path": {"type": "string", "default": "runs/pharma/warehouse.sqlite"},
                "drug_query": {"type": "string"},
                "nct_ids": {"type": "array", "items": {"type": "string"}},
                "cutoff": {"type": "string", "description": "Optional ISO date YYYY-MM-DD"},
                "max_studies": {"type": "integer", "minimum": 1},
            },
            "required": ["snapshot_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pharma_import_orange_book",
        "description": (
            "Bulk-load an FDA Orange Book tilde-delimited .zip or directory snapshot (products, patent, exclusivity) "
            "into PharmaWarehouse with bitemporal cutoff enforcement and automatic .txt variable manifests."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot_path": {"type": "string"},
                "warehouse_path": {"type": "string", "default": "runs/pharma/warehouse.sqlite"},
                "drug_query": {"type": "string"},
                "cutoff": {"type": "string", "description": "Optional ISO date YYYY-MM-DD"},
                "max_products": {"type": "integer", "minimum": 1},
            },
            "required": ["snapshot_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "feeds_list",
        "description": (
            "List verified zero-auth RSS 2.0, Atom 1.0, and incremental REST delta feeds configured in "
            "registry/feeds.yaml, optionally filtered by organism group or commercial-safe license status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "organism": {
                    "type": "string",
                    "enum": ["fungi", "yeast", "bacteria", "archaea"],
                },
                "commercial_safe": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "crawl_feeds",
        "description": (
            "Incrementally crawl curated RSS/Atom/REST delta feeds, arbitrary ad-hoc RSS/Atom URLs, or dynamic "
            "topic windows with persistent ETag/Last-Modified/seen_ids checkpoints and immutable raw byte capture."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {"type": "array", "items": {"type": "string"}},
                "all_feeds": {"type": "boolean", "default": False},
                "urls": {"type": "array", "items": {"type": "string"}},
                "topic": {"type": "string"},
                "since": {"type": "string", "description": "Optional ISO date YYYY-MM-DD"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
                "checkpoint_file": {"type": "string", "default": "runs/feeds/feed_checkpoints.json"},
                "reset_checkpoint": {"type": "boolean", "default": False},
                "output_root": {"type": "string", "default": "runs/feeds"},
                "commercial_safe": {"type": "boolean", "default": False},
                "warehouse_path": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "compile_database_migration",
        "description": (
            "Consolidate pulled RunStore bundles and SQLite PharmaWarehouse files into consolidated.sqlite "
            "(FK-verified), RFC-4180 CSVs, PostgreSQL 16+/pgvector DDL & \\copy scripts, optional DuckDB/Parquet, "
            "variables_schema.txt, and migration_manifest.json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "output_dir": {"type": "string"},
                "dialect": {
                    "type": "string",
                    "enum": ["all", "postgres", "duckdb", "sqlite"],
                    "default": "all",
                },
                "embedding_dim": {"type": "integer", "minimum": 1, "default": 768},
            },
            "required": ["targets", "output_dir"],
            "additionalProperties": False,
        },
    },
]

COMPACT_TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_tools",
        "description": (
            "Progressive discovery across Fungi's Bio Break MCP tools. Search by keyword (e.g. 'pack', "
            "'crosswalk', 'model', 'verify', 'compound') or omit query to list all tool schemas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string", "default": ""}},
            "additionalProperties": False,
        },
    },
    {
        "name": "call_tool",
        "description": "Invoke any Fungi's Bio Break tool discovered via search_tools by name and arguments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "arguments": {"type": "object", "default": {}},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
]


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "search_tools":
        q = str(arguments.get("query") or "").strip().lower()
        matched = [t for t in TOOLS if not q or q in t["name"].lower() or q in t["description"].lower()]
        return {"count": len(matched), "tools": matched}

    if name == "call_tool":
        inner_name = str(arguments["name"])
        if inner_name == "call_tool":
            raise ValueError("Recursive call_tool invocation is not allowed")
        inner_args = arguments.get("arguments") or {}
        if not isinstance(inner_args, dict):
            raise ValueError("call_tool 'arguments' must be an object")
        return _call_tool(inner_name, inner_args)

    if name == "sources_list":
        organism = arguments.get("organism")
        modality = arguments.get("modality")
        connector = arguments.get("connector")
        comm_safe = bool(arguments.get("commercial_safe", False))
        selected = [
            s.model_dump(mode="json")
            for s in load_sources().values()
            if (not organism or organism in s.organism_groups)
            and (not modality or modality in s.modalities)
            and (not connector or connector == s.connector)
            and (not comm_safe or supports_commercial_safe_execution(s)[0])
        ]
        return {"count": len(selected), "sources": selected}

    if name == "sources_show":
        return get_source(str(arguments["source_id"])).model_dump(mode="json")

    if name == "packs_list":
        organism = arguments.get("organism")
        packs = [
            p.model_dump(mode="json") for p in load_packs().values() if (not organism or organism in p.organism_groups)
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
            commercial_safe=bool(arguments.get("commercial_safe", False)),
        )
        return {"pack_dir": str(pack_dir), "manifest": pack_manifest.model_dump(mode="json")}

    if name == "models_list":
        organism = arguments.get("organism")
        pack_id = arguments.get("pack_id")
        modality = arguments.get("modality")
        comm_safe = bool(arguments.get("commercial_safe", False))
        models = [
            m.model_dump(mode="json")
            for m in load_models().values()
            if (not organism or organism in m.organism_groups)
            and (not pack_id or pack_id in m.domain_packs)
            and (not modality or modality == m.modality)
            and (not comm_safe or m.commercial_safe)
        ]
        return {"count": len(models), "models": models}

    if name == "inspect_model":
        run_dir, manifest, spec = inspect_model(
            str(arguments["model_or_repo"]),
            use_pinned=bool(arguments.get("use_pinned", True)),
            commercial_safe=bool(arguments.get("commercial_safe", False)),
            output_root=Path(str(arguments.get("output_root", "runs"))),
        )
        return {
            "run_dir": str(run_dir),
            "curated_model": spec.model_dump(mode="json") if spec else None,
            "manifest": manifest.model_dump(mode="json"),
        }

    if name == "resolve_taxon":
        options: dict[str, Any] = {"gbif_kingdom": str(arguments.get("gbif_kingdom", "Fungi"))}
        if arguments.get("commercial_safe"):
            options["commercial_safe"] = True
        run_dir, manifest = execute(
            "resolve",
            list(arguments.get("sources") or ["gbif", "ncbi-taxonomy", "checklistbank", "global-names-verifier"]),
            str(arguments["name"]),
            limit=int(arguments.get("limit", 10)),
            output_root=Path(str(arguments.get("output_root", "runs"))),
            options=options,
        )
        return {"run_dir": str(run_dir), "manifest": manifest.model_dump(mode="json")}

    if name == "collect_taxon":
        options = {"gbif_kingdom": str(arguments.get("gbif_kingdom", "Fungi"))}
        if arguments.get("commercial_safe"):
            options["commercial_safe"] = True
        run_dir, manifest = execute(
            "collect_taxon",
            list(arguments.get("sources") or ["gbif", "uniprot", "europe-pmc", "rcsb-pdb"]),
            str(arguments["name"]),
            limit=int(arguments.get("limit", 10)),
            output_root=Path(str(arguments.get("output_root", "runs"))),
            options=options,
        )
        return {"run_dir": str(run_dir), "manifest": manifest.model_dump(mode="json")}

    if name == "lookup_identifier":
        options = {}
        if arguments.get("compound_namespace"):
            options["compound_namespace"] = str(arguments["compound_namespace"])
        if arguments.get("commercial_safe"):
            options["commercial_safe"] = True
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

    if name == "verify_artifact":
        report = verify_artifact_dir(
            Path(str(arguments["target_dir"])),
            require_commercial_safe=bool(arguments.get("commercial_safe", False)),
        )
        return report.model_dump(mode="json")

    if name == "cite_run":
        bundle = build_citation_bundle(Path(str(arguments["run_dir"])))
        fmt = str(arguments.get("format", "markdown"))
        rendered = render_citations(bundle, fmt=fmt)  # type: ignore[arg-type]
        return {"format": fmt, "rendered": rendered, "bundle": bundle}

    if name == "pharma_resolve_drug":
        from fungis_bio_break.pharma.resolution import PharmaceuticalEntityResolver

        drug, ambiguous = PharmaceuticalEntityResolver().resolve_drug(
            str(arguments["query"]),
            resolve_live=bool(arguments.get("resolve_live", False)),
        )
        return {
            "drug": drug.model_dump(mode="json"),
            "ambiguous_candidates": [a.model_dump(mode="json") for a in ambiguous],
        }

    if name == "pharma_investigate":
        from datetime import date as _date

        from fungis_bio_break.pharma.warehouse import PharmaWarehouse
        from fungis_bio_break.pharma.workflow import run_research_lifecycle

        cutoff_raw = arguments.get("cutoff")
        cutoff_val = _date.fromisoformat(str(cutoff_raw)) if cutoff_raw else None
        wh_path = Path(str(arguments.get("warehouse_path", "runs/pharma/warehouse.sqlite")))
        with PharmaWarehouse(wh_path) as wh:
            rep = run_research_lifecycle(
                str(arguments["query"]),
                warehouse=wh,
                indication=str(arguments["indication"]) if arguments.get("indication") else None,
                prediction_cutoff=cutoff_val,
                collect_live=bool(arguments.get("collect_live", True)),
                limit=int(arguments.get("limit", 5)),
                commercial_safe=bool(arguments.get("commercial_safe", False)),
            )
        return rep.model_dump(mode="json")

    if name == "pharma_roles_list":
        from fungis_bio_break.pharma.roles import REQUIRED_19_ROLES

        return {"count": len(REQUIRED_19_ROLES), "roles": [r.model_dump(mode="json") for r in REQUIRED_19_ROLES]}

    if name == "pharma_hardware_probe":
        from fungis_bio_break.pharma.ai_runtime import SequentialModelManager, probe_hardware

        allow_gated = bool(arguments.get("allow_optional_gated", False))
        hw = probe_hardware()
        mgr = SequentialModelManager(permissive_only=not allow_gated, allow_optional_gated=allow_gated)
        return {
            "hardware": hw.model_dump(mode="json"),
            "eligible_medical_models": [m.model_dump(mode="json") for m in mgr.eligible_medical_models()],
        }

    if name == "export_variables_txt":
        from fungis_bio_break.schema_manifest import generate_variables_manifest

        raw_targets = [Path(str(p)) for p in (arguments.get("targets") or [])]
        out_raw = arguments.get("output_path")
        out_path = Path(str(out_raw)) if out_raw else None
        dest, summary = generate_variables_manifest(raw_targets, output_path=out_path)
        return {**summary, "preview": "\n".join(dest.read_text(encoding="utf-8").splitlines()[:40])}

    if name == "pharma_import_aact":
        from datetime import date as _date

        from fungis_bio_break.pharma.aact_loader import import_aact_snapshot
        from fungis_bio_break.pharma.warehouse import PharmaWarehouse

        cutoff_raw = arguments.get("cutoff")
        cutoff_val = _date.fromisoformat(str(cutoff_raw)) if cutoff_raw else None
        wh_path = Path(str(arguments.get("warehouse_path", "runs/pharma/warehouse.sqlite")))
        nct_raw = arguments.get("nct_ids")
        nct_list = [str(x) for x in nct_raw] if isinstance(nct_raw, list) else None
        max_st = int(arguments["max_studies"]) if arguments.get("max_studies") is not None else None
        with PharmaWarehouse(wh_path) as wh:
            aact_rep = import_aact_snapshot(
                Path(str(arguments["snapshot_path"])),
                wh,
                drug_query=str(arguments["drug_query"]) if arguments.get("drug_query") else None,
                nct_ids=nct_list,
                prediction_cutoff=cutoff_val,
                max_studies=max_st,
            )
        return aact_rep.model_dump(mode="json")

    if name == "pharma_import_orange_book":
        from datetime import date as _date

        from fungis_bio_break.pharma.orange_book import import_orange_book_snapshot
        from fungis_bio_break.pharma.warehouse import PharmaWarehouse

        cutoff_raw = arguments.get("cutoff")
        cutoff_val = _date.fromisoformat(str(cutoff_raw)) if cutoff_raw else None
        wh_path = Path(str(arguments.get("warehouse_path", "runs/pharma/warehouse.sqlite")))
        max_prod = int(arguments["max_products"]) if arguments.get("max_products") is not None else None
        with PharmaWarehouse(wh_path) as wh:
            ob_rep = import_orange_book_snapshot(
                Path(str(arguments["snapshot_path"])),
                wh,
                drug_query=str(arguments["drug_query"]) if arguments.get("drug_query") else None,
                prediction_cutoff=cutoff_val,
                max_products=max_prod,
            )
        return ob_rep.model_dump(mode="json")

    if name == "feeds_list":
        from fungis_bio_break.feeds import load_feeds

        organism = arguments.get("organism")
        comm_safe = bool(arguments.get("commercial_safe", False))
        selected_feeds = [
            f.model_dump(mode="json")
            for f in load_feeds().values()
            if (not organism or organism in f.organism_groups)
            and (not comm_safe or supports_commercial_safe_execution(get_source(f.source_id))[0])
        ]
        return {"count": len(selected_feeds), "feeds": selected_feeds}

    if name == "crawl_feeds":
        from datetime import date as _date

        from fungis_bio_break.feeds import crawl_feeds
        from fungis_bio_break.pharma.warehouse import PharmaWarehouse

        since_raw = arguments.get("since")
        since_val = _date.fromisoformat(str(since_raw)) if since_raw else None
        raw_feeds = arguments.get("feeds")
        feed_ids = [str(x) for x in raw_feeds] if isinstance(raw_feeds, list) else None
        raw_urls = arguments.get("urls")
        custom_urls = [str(x) for x in raw_urls] if isinstance(raw_urls, list) else None
        wh_raw = arguments.get("warehouse_path")
        kwargs: dict[str, Any] = {
            "all_feeds": bool(arguments.get("all_feeds", False)),
            "custom_urls": custom_urls,
            "topic": str(arguments["topic"]) if arguments.get("topic") else None,
            "since": since_val,
            "limit": int(arguments.get("limit", 25)),
            "checkpoint_file": Path(str(arguments.get("checkpoint_file", "runs/feeds/feed_checkpoints.json"))),
            "reset_checkpoint": bool(arguments.get("reset_checkpoint", False)),
            "output_root": Path(str(arguments.get("output_root", "runs/feeds"))),
            "commercial_safe": bool(arguments.get("commercial_safe", False)),
        }
        if wh_raw:
            with PharmaWarehouse(Path(str(wh_raw))) as wh:
                _, crawl_rep = crawl_feeds(feed_ids, warehouse=wh, **kwargs)
        else:
            _, crawl_rep = crawl_feeds(feed_ids, **kwargs)
        return crawl_rep.model_dump(mode="json")

    if name == "compile_database_migration":
        from fungis_bio_break.migrate import compile_migration_bundle

        raw_targets = [Path(str(p)) for p in (arguments.get("targets") or [])]
        dialect_val = str(arguments.get("dialect", "all"))
        mig_rep = compile_migration_bundle(
            raw_targets,
            output_dir=Path(str(arguments["output_dir"])),
            dialect=dialect_val,  # type: ignore[arg-type]
            embedding_dim=int(arguments.get("embedding_dim", 768)),
        )
        return mig_rep.model_dump(mode="json")

    raise ValueError(f"Unknown MCP tool '{name}'")


def handle_request(request: dict[str, Any], *, compact: bool = False) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 MCP message and return a response dict (or None for notifications)."""

    method = request.get("method")
    req_id = request.get("id")
    params = request.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        requested_ver = str(params.get("protocolVersion") or "")
        negotiated = requested_ver if requested_ver in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fungis-bio-break", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        listed = COMPACT_TOOLS if compact else [*TOOLS, *COMPACT_TOOLS]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": listed}}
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


def serve_stdio(
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    *,
    compact: bool = False,
) -> int:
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
            response = handle_request(request, compact=compact)
        if response is not None:
            out_stream.write(json.dumps(response) + "\n")
            out_stream.flush()
    return 0
