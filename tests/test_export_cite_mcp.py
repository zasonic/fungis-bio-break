"""Offline tests for Wave 4 exports (CSV, Frictionless, RO-Crate, DuckDB), citations, and MCP server."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from fungis_bio_break.citations import build_citation_bundle, render_citations, write_citations
from fungis_bio_break.cli import run
from fungis_bio_break.export import export_duckdb, export_frictionless, export_rocrate, export_tabular
from fungis_bio_break.mcp_server import handle_request, serve_stdio
from fungis_bio_break.models import AssertionRecord, Provenance, RunManifest, SourceStatus, TaxonAssertion, utc_now
from fungis_bio_break.storage import RunStore


def _build_sample_run(tmp_path: Path) -> Path:
    store = RunStore(tmp_path / "20261226T000000Z-sample01")
    raw = store.save_raw("gbif", "occurrence-search", "https://api.gbif.org/v1/occurrence/search", b'{"results": []}')
    raw_bd = store.save_raw("bacdive", "fetch", "https://api.bacdive.dsmz.de/fetch/1", b'{"results": {}}')
    records = [
        AssertionRecord(
            record_id="gbif:occ:101",
            source="gbif",
            source_record_id="101",
            record_type="occurrence",
            title="Pleurotus ostreatus observation",
            source_url="https://www.gbif.org/occurrence/101",
            taxa=[
                TaxonAssertion(
                    scientific_name="Pleurotus ostreatus",
                    source="gbif",
                    gbif_usage_key="2537961",
                    rank="species",
                )
            ],
            attributes={"datasetKey": "50c9509d-22c7-4a22-a47d-8c48425ef4a7"},
            provenance=Provenance(
                source="gbif",
                source_homepage="https://www.gbif.org/",
                request_url=raw["request_url"],
                query={"scientific_name": "Pleurotus ostreatus"},
                raw_path=raw["path"],
                raw_sha256=raw["sha256"],
                connector_version="0.3.0",
                license_note="CC BY 4.0",
            ),
        ),
        AssertionRecord(
            record_id="bacdive:1",
            source="bacdive",
            source_record_id="1",
            record_type="strain",
            title="BacDive strain 1",
            source_url="https://bacdive.dsmz.de/strain/1",
            taxa=[TaxonAssertion(scientific_name="Escherichia coli", source="bacdive", ncbi_taxon_id=562)],
            attributes={"General": {"doi": "10.13145/bacdive1.2026"}},
            provenance=Provenance(
                source="bacdive",
                source_homepage="https://bacdive.dsmz.de/",
                request_url=raw_bd["request_url"],
                query={"species": "Escherichia coli"},
                raw_path=raw_bd["path"],
                raw_sha256=raw_bd["sha256"],
                connector_version="0.3.0",
                license_note="CC BY 4.0; DSI benefit-sharing obligations may apply",
            ),
        ),
    ]
    rec_file = store.write_records(records)
    statuses = [
        SourceStatus(
            source="gbif",
            status="success",
            complete=True,
            query={},
            record_count=1,
            request_urls=[raw["request_url"]],
        ),
        SourceStatus(
            source="bacdive",
            status="success",
            complete=True,
            query={},
            record_count=1,
            request_urls=[raw_bd["request_url"]],
        ),
    ]
    st_file = store.write_statuses(statuses)
    now = utc_now()
    manifest = RunManifest(
        run_id="20261226T000000Z-sample01",
        tool_version="0.3.0",
        command="collect Pleurotus ostreatus",
        query={"identifier": "Pleurotus ostreatus"},
        started_at=now,
        completed_at=now,
        record_count=len(records),
        statuses=statuses,
        raw_files=store.raw_files,
        retrieval_events=store.retrieval_events,
        output_files=[rec_file, st_file, "manifest.json"],
        limitations=["Records are source assertions."],
    )
    store.write_manifest(manifest)
    return store.run_dir


def test_wave4_tabular_frictionless_and_rocrate_exports(tmp_path):
    run_dir = _build_sample_run(tmp_path)

    rec_csv, tax_csv, counts = export_tabular(run_dir)
    assert counts == {"records": 2, "taxa": 2}
    assert "raw_sha256" in rec_csv.read_text(encoding="utf-8")
    assert "gbif_usage_key" in tax_csv.read_text(encoding="utf-8")

    pkg_path = export_frictionless(run_dir)
    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    assert pkg["profile"] == "tabular-data-package"
    assert pkg["x-fungis-bio-break"]["reconciled_record_count"] == 2
    assert any(r["name"] == "records" and r["hash"].startswith("sha256:") for r in pkg["resources"])

    crate_path = export_rocrate(run_dir)
    crate = json.loads(crate_path.read_text(encoding="utf-8"))
    assert crate["@context"] == "https://w3id.org/ro/crate/1.1/context"
    graph_types = {node["@type"] for node in crate["@graph"]}
    assert {"CreativeWork", "Dataset", "SoftwareApplication", "CreateAction", "File"} <= graph_types

    # CLI integration checks
    assert run(["export", "tabular", str(run_dir)]) == 0
    assert run(["export", "frictionless", str(run_dir)]) == 0
    assert run(["export", "rocrate", str(run_dir)]) == 0


def test_wave4_duckdb_optional_guard(tmp_path):
    run_dir = _build_sample_run(tmp_path)
    try:
        import duckdb  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError, match="analytics"):
            export_duckdb(run_dir)
    else:
        outputs = export_duckdb(run_dir, write_parquet=True)
        assert outputs["records"] == 2
        assert Path(outputs["duckdb"]).exists()


def test_wave4_citations_markdown_bibtex_and_csl(tmp_path, capsys):
    run_dir = _build_sample_run(tmp_path)
    bundle = build_citation_bundle(run_dir)
    assert "50c9509d-22c7-4a22-a47d-8c48425ef4a7" in bundle["record_identifiers"]["gbif_dataset_keys"]
    assert "10.13145/bacdive1.2026" in bundle["record_identifiers"]["strain_dois"]

    md_path, md = write_citations(run_dir, fmt="markdown")
    assert md_path.exists()
    assert "DSI benefit-sharing" in md
    assert "50c9509d-22c7-4a22-a47d-8c48425ef4a7" in md

    bib = render_citations(bundle, fmt="bibtex")
    assert "@software{" in bib
    assert "@misc{source_gbif_" in bib

    csl = json.loads(render_citations(bundle, fmt="csl-json"))
    assert csl[0]["type"] == "software"

    assert run(["cite", str(run_dir), "--format", "bibtex", "--stdout"]) == 0
    assert "@software{" in capsys.readouterr().out


def test_mcp_server_protocol_and_tools(tmp_path):
    run_dir = _build_sample_run(tmp_path)

    init_resp = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["serverInfo"]["name"] == "fungis-bio-break"
    assert handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert handle_request({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"] == {}

    tools_resp = handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    expected_tools = {
        "sources_list",
        "sources_show",
        "resolve_taxon",
        "collect_taxon",
        "lookup_identifier",
        "build_crosswalk",
        "cite_run",
    }
    assert expected_tools <= tool_names

    list_resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "sources_list", "arguments": {"organism": "yeast"}},
        }
    )
    assert list_resp["result"]["isError"] is False
    data = json.loads(list_resp["result"]["content"][0]["text"])
    assert data["count"] >= 20

    cite_resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "cite_run", "arguments": {"run_dir": str(run_dir)}},
        }
    )
    assert cite_resp["result"]["isError"] is False

    cw_resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "build_crosswalk", "arguments": {"run_dir": str(run_dir)}},
        }
    )
    assert cw_resp["result"]["isError"] is False

    err_resp = handle_request(
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "unknown_tool", "arguments": {}}}
    )
    assert err_resp["result"]["isError"] is True

    # Exercise stdio loop including parse error and unknown method
    stdin = io.StringIO(
        '{"jsonrpc":"2.0","id":10,"method":"ping"}\n'
        '{bad json\n'
        '{"jsonrpc":"2.0","id":11,"method":"does/not/exist"}\n'
    )
    stdout = io.StringIO()
    assert serve_stdio(stdin=stdin, stdout=stdout) == 0
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert lines[0]["id"] == 10
    assert lines[1]["error"]["code"] == -32700
    assert lines[2]["error"]["code"] == -32601
