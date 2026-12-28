"""Offline tests for v0.4.0 connectors (GloBI, ChecklistBank, ChEMBL, ChEBI, iNaturalist),
PubChem CID/InChIKey namespaces, and Wave 5 declarative domain packs.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from fungis_bio_break.cli import run
from fungis_bio_break.connectors.chebi import ChEBIConnector
from fungis_bio_break.connectors.checklistbank import ChecklistBankConnector
from fungis_bio_break.connectors.chembl import ChEMBLConnector
from fungis_bio_break.connectors.globi import GloBIConnector
from fungis_bio_break.connectors.inaturalist import INaturalistConnector
from fungis_bio_break.connectors.pubchem import PubChemConnector
from fungis_bio_break.crosswalk import build_crosswalk
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.mcp_server import handle_request
from fungis_bio_break.models import RunManifest, SourceStatus, utc_now
from fungis_bio_break.packs import get_pack, load_packs, run_pack
from fungis_bio_break.storage import RunStore


def test_pubchem_supports_cid_and_inchikey_without_inferring_organism(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "pubchem"})
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "PropertyTable": {
                    "Properties": [
                        {
                            "CID": 2244,
                            "Title": "Aspirin",
                            "MolecularFormula": "C9H8O4",
                            "InChIKey": "BSYNRYMUTXBXSQ-UHFFFAOYSA-N",
                        }
                    ]
                }
            },
            request=request,
        )

    ctx = make_context(handler, source)
    res_cid = PubChemConnector().lookup("cid:2244", 5, ctx)
    assert res_cid.records[0].record_id == "pubchem:2244"
    assert res_cid.records[0].taxa == []
    assert res_cid.records[0].attributes["query_namespace"] == "cid"
    assert "/compound/cid/2244/" in seen_paths[-1]

    res_ik = PubChemConnector().lookup("bsynrymutxbxsq-uhfffaoysa-n", 5, ctx)
    assert res_ik.records[0].attributes["query_namespace"] == "inchikey"
    assert res_ik.records[0].taxa == []
    assert "/compound/inchikey/BSYNRYMUTXBXSQ-UHFFFAOYSA-N/" in seen_paths[-1]

    res_prefixed_ik = PubChemConnector().lookup("inchikey:bsynrymutxbxsq-uhfffaoysa-n", 5, ctx)
    assert res_prefixed_ik.records[0].attributes["query_namespace"] == "inchikey"

    with pytest.raises(ConnectorError, match="numeric CID"):
        PubChemConnector().lookup("cid:not-a-number", 5, ctx)

    ctx.options["compound_namespace"] = "inchikey"
    with pytest.raises(ConnectorError, match="27-character"):
        PubChemConnector().lookup("short-key", 5, ctx)


def test_globi_normalizes_interaction_and_study_provenance(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "globi"})

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["includeObservations"] == "true"
        assert request.url.params["type"] == "json.v2"
        return httpx.Response(
            200,
            json=[
                {
                    "interaction_type": "parasiteOf",
                    "source_taxon_name": "Pleurotus ostreatus",
                    "source_taxon_external_id": "NCBI:5322",
                    "target_taxon_name": "Panagrellus redivivus",
                    "target_taxon_external_id": "NCBI:6233",
                    "study": "https://doi.org/10.1016/j.ecoinf.2014.07.001",
                    "study_title": "Nematophagous basidiomycete interactions",
                }
            ],
            request=request,
        )

    ctx = make_context(handler, source)
    result = GloBIConnector().collect_taxon("Pleurotus ostreatus", 5, ctx)
    assert len(result.records) == 1
    assert result.complete is True
    rec = result.records[0]
    assert rec.record_type == "interaction"
    assert rec.taxa[0].scientific_name == "Pleurotus ostreatus"
    assert rec.attributes["target_taxon_name"] == "Panagrellus redivivus"
    assert rec.attributes["study_title"] == "Nematophagous basidiomycete interactions"

    # Hitting requested limit sets complete=False because json.v2 omits total_count
    result_capped = GloBIConnector().collect_taxon("Pleurotus ostreatus", 1, ctx)
    assert result_capped.complete is False


def test_checklistbank_resolve_lookup_and_sssom_curie(make_context, source_spec, tmp_path):
    source = source_spec.model_copy(update={"id": "checklistbank"})

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "/nameusage/search" in path:
            return httpx.Response(
                200,
                json={
                    "total": 1,
                    "result": [
                        {
                            "id": "4KF6G",
                            "classification": [{"name": "Fungi", "rank": "kingdom"}],
                            "usage": {
                                "datasetKey": 317052,
                                "id": "4KF6G",
                                "status": "accepted",
                                "label": "Pleurotus ostreatus (Jacq.) P. Kumm.",
                                "name": {
                                    "scientificName": "Pleurotus ostreatus",
                                    "authorship": "(Jacq.) P. Kumm.",
                                    "rank": "species",
                                    "code": "botanical",
                                },
                            },
                        }
                    ],
                },
                request=request,
            )
        if "/taxon/4KF6G" in path:
            return httpx.Response(
                200,
                json={
                    "datasetKey": 317052,
                    "id": "4KF6G",
                    "status": "accepted",
                    "label": "Pleurotus ostreatus (Jacq.) P. Kumm.",
                    "name": {"scientificName": "Pleurotus ostreatus", "rank": "species"},
                },
                request=request,
            )
        return httpx.Response(404, request=request)

    ctx = make_context(handler, source)
    resolved = ChecklistBankConnector().resolve("Pleurotus ostreatus", 5, ctx)
    assert len(resolved.records) == 1
    assert resolved.complete is True
    rec = resolved.records[0]
    assert rec.record_id == "checklistbank:317052:4KF6G"
    assert rec.taxa[0].source_taxon_id == "317052:4KF6G"

    looked_up = ChecklistBankConnector().lookup("317052:4KF6G", 5, ctx)
    assert len(looked_up.records) == 1
    assert looked_up.records[0].record_id == "checklistbank:317052:4KF6G"

    # Verify ChecklistBank CURIE integration in Wave 3 SSSOM crosswalks
    run_dir = tmp_path / "clb-run"
    store = RunStore(run_dir)
    gbif_rec = rec.model_copy(
        update={
            "record_id": "gbif:2537857",
            "source": "gbif",
            "source_record_id": "2537857",
            "taxa": [
                rec.taxa[0].model_copy(
                    update={"source": "gbif", "source_taxon_id": "2537857", "gbif_usage_key": "2537857"}
                )
            ],
        }
    )
    store.write_records([rec, gbif_rec])
    sssom_path, _, report = build_crosswalk(run_dir)
    assert report.mapping_count == 1
    assert report.mappings[0].subject_id == "clb:317052:4KF6G"
    assert "clb: https://www.checklistbank.org/dataset/" in sssom_path.read_text(encoding="utf-8")


def test_chembl_molecule_target_and_activity_boundaries(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "chembl"})

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/molecule/CHEMBL25.json"):
            return httpx.Response(
                200,
                json={
                    "molecule_chembl_id": "CHEMBL25",
                    "pref_name": "ASPIRIN",
                    "molecule_type": "Small molecule",
                    "max_phase": "4.0",
                    "molecule_properties": {"full_molformula": "C9H8O4", "full_mwt": "180.16"},
                    "molecule_structures": {"standard_inchi_key": "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"},
                },
                request=request,
            )
        if path.endswith("/molecule/search.json"):
            return httpx.Response(
                200,
                json={
                    "page_meta": {"total_count": 1},
                    "molecules": [{"molecule_chembl_id": "CHEMBL106", "pref_name": "FLUCONAZOLE"}],
                },
                request=request,
            )
        if path.endswith("/target/CHEMBL5463.json"):
            return httpx.Response(
                200,
                json={
                    "target_chembl_id": "CHEMBL5463",
                    "pref_name": "Cytochrome P450 51",
                    "target_type": "SINGLE PROTEIN",
                    "organism": "Candida albicans",
                    "tax_id": 5476,
                    "target_components": [{"accession": "P10613"}],
                },
                request=request,
            )
        if path.endswith("/activity.json"):
            return httpx.Response(
                200,
                json={
                    "page_meta": {"total_count": 1},
                    "activities": [
                        {
                            "activity_id": 99001,
                            "molecule_chembl_id": "CHEMBL106",
                            "target_chembl_id": "CHEMBL5463",
                            "target_pref_name": "Cytochrome P450 51",
                            "target_organism": "Candida albicans",
                            "assay_chembl_id": "CHEMBL800001",
                            "assay_type": "B",
                            "standard_type": "IC50",
                            "standard_relation": "=",
                            "standard_value": "50.0",
                            "standard_units": "nM",
                            "pchembl_value": "7.30",
                        }
                    ],
                },
                request=request,
            )
        return httpx.Response(404, request=request)

    ctx = make_context(handler, source)
    connector = ChEMBLConnector()

    mol = connector.lookup("CHEMBL25", 5, ctx)
    assert mol.records[0].record_id == "chembl:CHEMBL25"
    assert mol.records[0].taxa == []

    search = connector.lookup("fluconazole", 5, ctx)
    assert search.records[0].record_id == "chembl:CHEMBL106"
    assert search.records[0].taxa == []

    target = connector.lookup("target:CHEMBL5463", 5, ctx)
    assert target.records[0].record_type == "target"
    assert target.records[0].taxa[0].scientific_name == "Candida albicans"
    assert target.records[0].taxa[0].ncbi_taxon_id == 5476

    act = connector.lookup("activity:CHEMBL106", 5, ctx)
    assert act.records[0].record_type == "bioactivity"
    # Activity record keeps assay target organism in attributes, never as producer taxon
    assert act.records[0].taxa == []
    assert act.records[0].attributes["target_organism"] == "Candida albicans"
    assert act.records[0].attributes["pchembl_value"] == "7.30"


def test_chebi_compound_and_es_search_do_not_infer_organism(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "chebi"})

    def handler(request: httpx.Request) -> httpx.Response:
        if "/compound/27732/" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "chebi_accession": "CHEBI:27732",
                    "ascii_name": "caffeine",
                    "definition": "A trimethylxanthine alkaloid.",
                    "stars": 3,
                    "chemical_data": {"formula": "C8H10N4O2", "mass": 194.19},
                    "default_structure": {"standard_inchi_key": "RYYVLZVUVIJVGH-UHFFFAOYSA-N"},
                },
                request=request,
            )
        if "/es_search/" in request.url.path:
            assert request.url.params["term"] == "amphotericin B"
            return httpx.Response(
                200,
                json={
                    "total": {"value": 1},
                    "results": [
                        {
                            "_source": {
                                "chebi_accession": "CHEBI:2682",
                                "ascii_name": "amphotericin B",
                                "stars": 3,
                            }
                        }
                    ],
                },
                request=request,
            )
        return httpx.Response(404, request=request)

    ctx = make_context(handler, source)
    connector = ChEBIConnector()

    by_id = connector.lookup("CHEBI:27732", 5, ctx)
    assert by_id.records[0].record_id == "chebi:CHEBI:27732"
    assert by_id.records[0].taxa == []
    assert by_id.records[0].attributes["formula"] == "C8H10N4O2"

    by_term = connector.lookup("amphotericin B", 5, ctx)
    assert by_term.records[0].record_id == "chebi:CHEBI:2682"
    assert by_term.records[0].taxa == []


def test_inaturalist_preserves_independent_observation_and_photo_licenses(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "inaturalist"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "total_results": 1,
                "results": [
                    {
                        "id": 250001234,
                        "quality_grade": "research",
                        "license_code": None,
                        "observed_on": "2026-10-14",
                        "obscured": True,
                        "geoprivacy": "obscured",
                        "location": "37.77,-122.41",
                        "taxon": {"id": 48494, "name": "Pleurotus ostreatus", "rank": "species"},
                        "user": {"login": "mycophile"},
                        "photos": [
                            {
                                "id": 9001,
                                "license_code": "cc-by-nc",
                                "attribution": "(c) mycophile, some rights reserved (CC BY-NC)",
                                "url": "https://static.inaturalist.org/photos/9001/square.jpg",
                            }
                        ],
                    }
                ],
            },
            request=request,
        )

    ctx = make_context(handler, source)
    res = INaturalistConnector().collect_taxon("Pleurotus ostreatus", 5, ctx)
    assert len(res.records) == 1
    rec = res.records[0]
    assert rec.record_id == "inaturalist:250001234"
    assert rec.attributes["license_code"] is None
    assert rec.attributes["photos"][0]["license_code"] == "cc-by-nc"
    assert rec.attributes["obscured"] is True
    assert "research grade is not equivalent" in (res.message or "")


def test_domain_packs_registry_cli_mcp_and_fault_isolation(monkeypatch, tmp_path, capsys):
    packs = load_packs()
    assert set(packs) == {
        "mycorrhizal-ecology",
        "clinical-famr",
        "natural-products",
        "yeast-systems",
        "prokaryote-strains",
        "fungal-pharma",
        "bacterial-pharma",
    }
    assert get_pack("prokaryote-strains").default_gbif_kingdom == "Bacteria"

    # CLI listing and show
    assert run(["pack", "list", "--organism", "bacteria", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert {p["id"] for p in listed} == {"natural-products", "prokaryote-strains", "bacterial-pharma"}

    assert run(["pack", "show", "mycorrhizal-ecology"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert "globi" in shown["collect_sources"]

    # Replay `execute` inside packs.py so we test pack orchestration + optional source fault isolation offline
    def offline_replay_execute(operation, sources, identifier, *, limit, output_root: Path, options=None):
        run_id = f"offline-{operation}"
        store = RunStore(output_root / run_id)
        now = utc_now()
        statuses: list[SourceStatus] = []
        for idx, sid in enumerate(sources):
            is_degraded = operation == "collect_taxon" and idx == len(sources) - 1
            statuses.append(
                SourceStatus(
                    source=sid,
                    status="error" if is_degraded else "empty",
                    complete=not is_degraded,
                    query={"operation": operation, "identifier": identifier},
                    record_count=0,
                    error_code="http_error" if is_degraded else None,
                    message="Upstream timeout during offline replay" if is_degraded else "0 records",
                )
            )
        rec_file = store.write_records([])
        st_file = store.write_statuses(statuses)
        manifest = RunManifest(
            run_id=run_id,
            tool_version="0.4.0",
            command=f"{operation} {identifier}",
            query={"operation": operation, "identifier": identifier},
            started_at=now,
            completed_at=now,
            record_count=0,
            statuses=statuses,
            raw_files=[],
            retrieval_events=[],
            output_files=[rec_file, st_file, "manifest.json"],
            limitations=[],
        )
        store.write_manifest(manifest)
        return store.run_dir, manifest

    monkeypatch.setattr("fungis_bio_break.packs.execute", offline_replay_execute)

    pack_dir, pack_manifest = run_pack(
        "mycorrhizal-ecology",
        "Pleurotus ostreatus",
        limit=2,
        output_root=tmp_path / "pack-runs",
    )
    assert (pack_dir / "pack-manifest.json").exists()
    assert pack_manifest.degraded_sources == ["openalex"]

    # Default CLI run isolates optional upstream failure (exit 0), while --strict exits 2
    assert (
        run(
            [
                "pack",
                "run",
                "mycorrhizal-ecology",
                "Pleurotus ostreatus",
                "--limit",
                "2",
                "--output-root",
                str(tmp_path / "cli-pack"),
            ]
        )
        == 0
    )
    assert (
        run(
            [
                "pack",
                "run",
                "mycorrhizal-ecology",
                "Pleurotus ostreatus",
                "--limit",
                "2",
                "--strict",
                "--output-root",
                str(tmp_path / "cli-pack-strict"),
            ]
        )
        == 2
    )
    capsys.readouterr()

    # MCP tools: packs_list and run_pack
    mcp_list = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "packs_list", "arguments": {"organism": "yeast"}},
        }
    )
    assert mcp_list is not None
    mcp_list_payload = json.loads(mcp_list["result"]["content"][0]["text"])
    assert mcp_list_payload["count"] == 4

    mcp_run = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "run_pack",
                "arguments": {
                    "pack_id": "clinical-famr",
                    "name": "Candida albicans",
                    "limit": 2,
                    "output_root": str(tmp_path / "mcp-pack"),
                },
            },
        }
    )
    assert mcp_run is not None
    assert mcp_run["result"]["isError"] is False
    mcp_run_payload = json.loads(mcp_run["result"]["content"][0]["text"])
    assert mcp_run_payload["manifest"]["pack_id"] == "clinical-famr"
