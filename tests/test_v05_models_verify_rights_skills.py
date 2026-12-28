"""Offline tests for v0.5.0: Hugging Face Hub zero-weight connector, curated biological
foundation models registry, `--commercial-safe` rights gating, `fbb verify` SHA-256/schema
auditor, compact MCP discovery, and portable Agent Skill / BioContextAI descriptors.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import yaml

from fungis_bio_break import __version__
from fungis_bio_break.cli import run
from fungis_bio_break.connectors.gbif import GBIFConnector
from fungis_bio_break.connectors.huggingface_hub import HuggingFaceHubConnector
from fungis_bio_break.connectors.inaturalist import INaturalistConnector
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.fetch import fetch_recipe
from fungis_bio_break.mcp_server import handle_request
from fungis_bio_break.models import AssertionRecord, Provenance, RunManifest, SourceStatus, TaxonAssertion, utc_now
from fungis_bio_break.models_hub import get_model, inspect_model, load_models, models_for_pack
from fungis_bio_break.registry import get_source
from fungis_bio_break.rights import assess_source_commercial_safety, supports_commercial_safe_execution
from fungis_bio_break.runner import execute
from fungis_bio_break.storage import RunStore
from fungis_bio_break.verify import verify_artifact_dir

ROOT = Path(__file__).resolve().parents[1]


def test_huggingface_hub_connector_revisions_lfs_and_commercial_gate(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "huggingface-hub", "license_verified": True})

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "/api/models/imageomics/bioclip-2" in path:
            return httpx.Response(
                200,
                json={
                    "id": "imageomics/bioclip-2",
                    "sha": "2957b322090f9cb17ae72c71981c7218a28d81e0",
                    "pipeline_tag": "zero-shot-image-classification",
                    "library_name": "open_clip",
                    "gated": False,
                    "downloads": 327878,
                    "likes": 44,
                    "cardData": {"license": ["mit"]},
                    "tags": ["open_clip", "biology", "fungi"],
                    "siblings": [
                        {
                            "rfilename": "open_clip_model.safetensors",
                            "blobId": "abc123",
                            "lfs": {"sha256": "f" * 64, "size": 1712000000},
                        }
                    ],
                },
                request=request,
            )
        if "/api/models/zhangtaolab/FungiHelixSeek" in path:
            return httpx.Response(
                200,
                json={
                    "id": "zhangtaolab/FungiHelixSeek",
                    "sha": "4602d69a9282da67a698dbb28d50d0c5abde26fb",
                    "gated": False,
                    "cardData": {"license": "cc-by-nc-4.0"},
                    "config": {"auto_map": {"AutoModel": "modeling_helixseek.HelixSeekModel"}},
                    "tags": ["transformers", "fungi"],
                    "siblings": [],
                },
                request=request,
            )
        if "/api/datasets/zhangtaolab/fungi-its-barcodes" in path:
            return httpx.Response(
                200,
                json={
                    "id": "zhangtaolab/fungi-its-barcodes",
                    "sha": "51b4f6c6522a88416b8b44ca958371655532e7ae",
                    "gated": False,
                    "cardData": {"license": "cc-by-nc-4.0"},
                    "tags": ["fungi", "ITS"],
                    "siblings": [],
                },
                request=request,
            )
        if path == "/api/models":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "imageomics/bioclip-2",
                        "sha": "2957b322090f9cb17ae72c71981c7218a28d81e0",
                        "gated": False,
                        "cardData": {"license": "mit"},
                    },
                    {
                        "id": "zhangtaolab/FungiHelixSeek",
                        "sha": "4602d69a9282da67a698dbb28d50d0c5abde26fb",
                        "gated": False,
                        "cardData": {"license": "cc-by-nc-4.0"},
                    },
                ],
                request=request,
            )
        return httpx.Response(404, request=request)

    ctx = make_context(handler, source)
    connector = HuggingFaceHubConnector()

    bioclip = connector.lookup("imageomics/bioclip-2@2957b322090f9cb17ae72c71981c7218a28d81e0", 5, ctx)
    rec = bioclip.records[0]
    assert rec.record_type == "ml_model"
    assert rec.taxa == []
    assert rec.attributes["commercial_safe"] is True
    assert rec.attributes["files"][0]["lfs_sha256"] == "f" * 64

    helix = connector.lookup("zhangtaolab/FungiHelixSeek", 5, ctx)
    assert helix.records[0].attributes["commercial_safe"] is False
    assert helix.records[0].attributes["requires_trust_remote_code"] is True

    ds = connector.lookup("dataset:zhangtaolab/fungi-its-barcodes", 5, ctx)
    assert ds.records[0].record_type == "ml_dataset"
    assert ds.records[0].taxa == []

    # Under --commercial-safe, search filters out cc-by-nc-4.0 and direct lookup fails closed
    ctx.options["commercial_safe"] = True
    filtered_search = connector.lookup("search:fungi", 10, ctx)
    assert [r.source_record_id for r in filtered_search.records] == ["imageomics/bioclip-2"]

    with pytest.raises(ConnectorError, match="excluded under --commercial-safe"):
        connector.lookup("zhangtaolab/FungiHelixSeek", 5, ctx)


def test_curated_models_registry_and_commercial_filtering(capsys):
    models = load_models()
    assert len(models) == 32
    assert get_model("bioclip-2").commercial_safe is True
    assert get_model("fungihelixseek-taxonomy").commercial_safe is False

    eco_all = models_for_pack("mycorrhizal-ecology", commercial_safe_only=False)
    eco_comm = models_for_pack("mycorrhizal-ecology", commercial_safe_only=True)
    assert len(eco_all) > len(eco_comm)
    assert all(m.commercial_safe for m in eco_comm)

    assert run(["models", "list", "--pack", "natural-products", "--commercial-safe", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert {m["id"] for m in out} >= {"boltz-2", "iceberg-ms2", "mist-cf", "molformer-xl"}

    with pytest.raises(ValueError, match="excluded under --commercial-safe"):
        inspect_model("fungihelixseek-taxonomy", commercial_safe=True)


def test_commercial_safe_rights_across_sources_gbif_inaturalist_and_fetch(make_context, tmp_path):
    # AlphaFold DB standard predictions are CC BY 4.0 -> commercial-safe
    assert assess_source_commercial_safety(get_source("alphafold-db"))[0] is True
    # BacDive requests DSMZ commercial contact and notes DSI -> blocked under uniform commercial-safe
    assert assess_source_commercial_safety(get_source("bacdive"))[0] is False
    # PubChem has license_verified=False -> blocked
    assert supports_commercial_safe_execution(get_source("pubchem"))[0] is False
    # GBIF and iNaturalist support per-record query-time commercial filtering
    assert supports_commercial_safe_execution(get_source("gbif"))[0] is True
    assert supports_commercial_safe_execution(get_source("inaturalist"))[0] is True

    # Runner blocks unverified source before making any HTTP call under commercial_safe=True
    _, blocked_manifest = execute(
        "lookup",
        ["pubchem"],
        "aspirin",
        limit=1,
        output_root=tmp_path / "blocked-runs",
        options={"commercial_safe": True},
    )
    assert blocked_manifest.statuses[0].status == "error"
    assert blocked_manifest.statuses[0].error_code == "rights_restricted"

    # Fetch blocks unverified recipe under commercial_safe=True
    with pytest.raises(ValueError, match="blocked by --commercial-safe"):
        fetch_recipe("fungamr-catalog", output_dir=tmp_path / "fetched", commercial_safe=True)

    # GBIF occurrence connector filters out CC-BY-NC occurrences/media when commercial_safe=True
    def gbif_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get_list("license") == ["CC0_1_0", "CC_BY_4_0"]
        return httpx.Response(
            200,
            json={
                "count": 2,
                "results": [
                    {
                        "key": 101,
                        "scientificName": "Pleurotus ostreatus",
                        "license": "http://creativecommons.org/licenses/by/4.0/legalcode",
                        "media": [
                            {"type": "StillImage", "license": "http://creativecommons.org/licenses/by-nc/4.0/"},
                            {"type": "StillImage", "license": "http://creativecommons.org/publicdomain/zero/1.0/"},
                        ],
                    },
                    {
                        "key": 102,
                        "scientificName": "Pleurotus ostreatus",
                        "license": "http://creativecommons.org/licenses/by-nc/4.0/legalcode",
                    },
                ],
            },
            request=request,
        )

    gbif_ctx = make_context(gbif_handler, get_source("gbif"))
    gbif_ctx.options["commercial_safe"] = True
    gbif_res = GBIFConnector().collect_taxon("Pleurotus ostreatus", 5, gbif_ctx)
    assert len(gbif_res.records) == 1
    assert len(gbif_res.records[0].attributes["media"]) == 1

    # iNaturalist connector filters out non-commercial observations and non-commercial photos
    def inat_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["license"] == "cc0,cc-by,cc-by-sa"
        return httpx.Response(
            200,
            json={
                "total_results": 2,
                "results": [
                    {
                        "id": 501,
                        "quality_grade": "research",
                        "license_code": "cc-by",
                        "taxon": {"id": 48494, "name": "Pleurotus ostreatus"},
                        "photos": [
                            {"id": 1, "license_code": "cc-by", "url": "https://www.inaturalist.org/photos/1"},
                            {"id": 2, "license_code": None, "url": "https://www.inaturalist.org/photos/2"},
                        ],
                    },
                    {
                        "id": 502,
                        "quality_grade": "research",
                        "license_code": "cc-by-nc",
                        "taxon": {"id": 48494, "name": "Pleurotus ostreatus"},
                        "photos": [],
                    },
                ],
            },
            request=request,
        )

    # Separate tmp subdir so RunStore doesn't collide with gbif_ctx
    inat_store = RunStore(tmp_path / "inat-run")
    inat_client = httpx.Client(transport=httpx.MockTransport(inat_handler))
    from fungis_bio_break.connectors.base import CollectionContext

    inat_ctx = CollectionContext(
        client=inat_client,
        store=inat_store,
        source=get_source("inaturalist"),
        options={"commercial_safe": True},
    )
    try:
        inat_res = INaturalistConnector().collect_taxon("Pleurotus ostreatus", 5, inat_ctx)
    finally:
        inat_client.close()
    assert len(inat_res.records) == 1
    assert inat_res.records[0].attributes["photo_count"] == 1


def test_verify_audits_sha256_tampering_provenance_boundaries_and_rights(tmp_path, capsys):
    run_dir = tmp_path / "verified-run"
    store = RunStore(run_dir)
    raw = store.save_raw(
        "chebi",
        "compound-detail",
        "https://www.ebi.ac.uk/chebi/backend/api/public/compound/27732/",
        b'{"id":27732}',
    )
    rec = AssertionRecord(
        record_id="chebi:CHEBI:27732",
        source="chebi",
        source_record_id="CHEBI:27732",
        record_type="compound",
        title="caffeine",
        taxa=[],
        attributes={"chebi_accession": "CHEBI:27732"},
        provenance=Provenance(
            source="chebi",
            source_homepage="https://www.ebi.ac.uk/chebi/",
            request_url="https://www.ebi.ac.uk/chebi/backend/api/public/compound/27732/",
            query={"chebi_id": "CHEBI:27732"},
            raw_path=raw["path"],
            raw_sha256=raw["sha256"],
            connector_version=__version__,
            license_note="CC BY 4.0",
        ),
    )
    rec_file = store.write_records([rec])
    statuses = [
        SourceStatus(
            source="chebi",
            status="success",
            complete=True,
            query={"chebi_id": "CHEBI:27732"},
            record_count=1,
        )
    ]
    st_file = store.write_statuses(statuses)
    now = utc_now()
    manifest = RunManifest(
        run_id="verified-run",
        tool_version=__version__,
        command="lookup CHEBI:27732",
        query={"chebi_id": "CHEBI:27732"},
        started_at=now,
        completed_at=now,
        record_count=1,
        statuses=statuses,
        raw_files=store.raw_files,
        retrieval_events=store.retrieval_events,
        output_files=[rec_file, st_file, "manifest.json"],
        limitations=[],
    )
    store.write_manifest(manifest)

    report = verify_artifact_dir(run_dir, require_commercial_safe=True)
    assert report.verified is True
    assert report.commercial_safe is True
    assert report.sha256_verified_files == 1
    assert run(["verify", str(run_dir), "--commercial-safe"]) == 0
    capsys.readouterr()

    # 1. Inject illegal taxon assertion onto a compound record -> verifier must catch boundary violation
    bad_rec = rec.model_copy(
        update={"taxa": [TaxonAssertion(scientific_name="Aspergillus niger", source="chebi")]}
    )
    (run_dir / "records.jsonl").write_text(bad_rec.model_dump_json() + "\n", encoding="utf-8")
    bad_report = verify_artifact_dir(run_dir)
    assert bad_report.verified is False
    assert any("Provenance boundary violation" in err for err in bad_report.errors)

    # Restore valid record, then tamper with raw bytes on disk -> verifier must catch SHA-256 mismatch
    (run_dir / "records.jsonl").write_text(rec.model_dump_json() + "\n", encoding="utf-8")
    raw_disk_path = run_dir / raw["path"]
    raw_disk_path.write_bytes(b'{"id":99999}')
    tampered_report = verify_artifact_dir(run_dir)
    assert tampered_report.verified is False
    assert any("SHA-256 mismatch" in err for err in tampered_report.errors)
    assert run(["verify", str(run_dir)]) == 1
    capsys.readouterr()


def test_mcp_protocol_negotiation_compact_discovery_and_skill_descriptors(tmp_path):
    # Protocol negotiation for MCP 2026-07-28
    init_resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2026-07-28"},
        },
        compact=True,
    )
    assert init_resp is not None
    assert init_resp["result"]["protocolVersion"] == "2026-07-28"

    # Compact mode lists only search_tools and call_tool
    compact_list = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, compact=True)
    assert compact_list is not None
    assert [t["name"] for t in compact_list["result"]["tools"]] == ["search_tools", "call_tool"]

    # Search for 'models' via search_tools, then call models_list via call_tool
    searched = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "search_tools", "arguments": {"query": "model"}},
        },
        compact=True,
    )
    assert searched is not None
    found_names = {t["name"] for t in json.loads(searched["result"]["content"][0]["text"])["tools"]}
    assert {"models_list", "inspect_model"} <= found_names

    called = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "call_tool",
                "arguments": {"name": "models_list", "arguments": {"commercial_safe": True}},
            },
        },
        compact=True,
    )
    assert called is not None
    assert called["result"]["isError"] is False
    models_payload = json.loads(called["result"]["content"][0]["text"])
    assert models_payload["count"] >= 10
    assert all(m["commercial_safe"] for m in models_payload["models"])

    # Verify Agent Skill, plugin.json, and BioContextAI Registry metadata files
    skill_md = (ROOT / "skills/fungis-bio-break/SKILL.md").read_text(encoding="utf-8")
    assert skill_md.startswith("---\n")
    frontmatter = yaml.safe_load(skill_md.split("---\n", 2)[1])
    assert frontmatter["name"] == "fungis-bio-break"
    assert "SSSOM" in frontmatter["description"]

    plugin_manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    assert plugin_manifest["version"] == __version__
    assert "skills/fungis-bio-break" in plugin_manifest["skills"]

    biocontext = yaml.safe_load((ROOT / "biocontext-meta.yaml").read_text(encoding="utf-8"))
    assert biocontext["@context"] == "https://schema.org"
    assert biocontext["@type"] == "SoftwareApplication"
    assert biocontext["identifier"] == "zasonic/fungis-bio-break"
    assert biocontext["license"] == "https://spdx.org/licenses/MIT.html"
    assert 1 <= len(biocontext["keywords"]) <= 10
    assert all(2 <= len(k) <= 30 for k in biocontext["keywords"])


def test_verify_pack_and_fetch_bundles_with_commercial_safe(monkeypatch, tmp_path, capsys):
    from fungis_bio_break.packs import run_pack

    # 1. Fetch bundle verification + commercial-safe audit
    def fetch_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"id: FYPO:0000001\nname: phenotype\n", request=request)

    with httpx.Client(transport=httpx.MockTransport(fetch_handler)) as client:
        fetch_dir, _ = fetch_recipe(
            "fypo-obo",
            output_dir=tmp_path / "fetched",
            commercial_safe=True,
            client=client,
        )
    fetch_ver = verify_artifact_dir(fetch_dir, require_commercial_safe=True)
    assert fetch_ver.verified is True
    assert fetch_ver.artifact_type == "fetch"
    assert fetch_ver.commercial_safe is True

    # 2. Commercial-safe pack execution + pack bundle verification + record rights audit
    def offline_pack_execute(operation, sources, identifier, *, limit, output_root: Path, options=None):
        run_id = f"offline-{operation}"
        store = RunStore(output_root / run_id)
        now = utc_now()
        raw = store.save_raw("gbif", operation, "https://api.gbif.org/v1/occurrence/search", b'{"results":[]}')
        prov = Provenance(
            source="gbif",
            source_homepage="https://www.gbif.org/",
            request_url="https://api.gbif.org/v1/occurrence/search",
            query={"q": identifier},
            raw_path=raw["path"],
            raw_sha256=raw["sha256"],
            connector_version=__version__,
            license_note="CC BY 4.0",
        )
        records: list[AssertionRecord] = []
        statuses: list[SourceStatus] = []
        for sid in sources:
            if sid == "gbif" and operation == "collect_taxon":
                records.append(
                    AssertionRecord(
                        record_id="gbif:999",
                        source="gbif",
                        source_record_id="999",
                        record_type="occurrence",
                        title=identifier,
                        taxa=[TaxonAssertion(scientific_name=identifier, source="gbif", gbif_usage_key="999")],
                        attributes={"license": "http://creativecommons.org/licenses/by/4.0/legalcode"},
                        provenance=prov,
                    )
                )
                cnt = 1
            elif sid == "inaturalist" and operation == "collect_taxon":
                inat_raw = store.save_raw(
                    "inaturalist", "obs", "https://api.inaturalist.org/v1/observations", b'{"results":[]}'
                )
                records.append(
                    AssertionRecord(
                        record_id="inaturalist:888",
                        source="inaturalist",
                        source_record_id="888",
                        record_type="occurrence",
                        title=identifier,
                        taxa=[TaxonAssertion(scientific_name=identifier, source="inaturalist", source_taxon_id="1")],
                        attributes={
                            "license_code": "cc-by",
                            "photos": [{"id": 1, "license_code": "cc-by"}],
                        },
                        provenance=prov.model_copy(
                            update={
                                "source": "inaturalist",
                                "raw_path": inat_raw["path"],
                                "raw_sha256": inat_raw["sha256"],
                            }
                        ),
                    )
                )
                cnt = 1
            else:
                cnt = 0
            statuses.append(
                SourceStatus(
                    source=sid,
                    status="success" if cnt else "empty",
                    complete=True,
                    query={"operation": operation},
                    record_count=cnt,
                )
            )
        rec_file = store.write_records(records)
        st_file = store.write_statuses(statuses)
        manifest = RunManifest(
            run_id=run_id,
            tool_version=__version__,
            command=f"{operation} {identifier}",
            query={"operation": operation},
            started_at=now,
            completed_at=now,
            record_count=len(records),
            statuses=statuses,
            raw_files=store.raw_files,
            retrieval_events=store.retrieval_events,
            output_files=[rec_file, st_file, "manifest.json"],
            limitations=[],
        )
        store.write_manifest(manifest)
        return store.run_dir, manifest

    monkeypatch.setattr("fungis_bio_break.packs.execute", offline_pack_execute)
    pack_dir, pack_manifest = run_pack(
        "mycorrhizal-ecology",
        "Pleurotus ostreatus",
        limit=2,
        output_root=tmp_path / "packs",
        commercial_safe=True,
    )
    assert set(pack_manifest.skipped_for_rights) == {
        "checklistbank",
        "global-names-verifier",
        "globi",
        "ncbi-taxonomy",
    }
    assert all(m["commercial_safe"] for m in pack_manifest.recommended_models)

    pack_ver = verify_artifact_dir(pack_dir, require_commercial_safe=True)
    assert pack_ver.verified is True
    assert pack_ver.artifact_type == "pack"
    assert pack_ver.commercial_safe is True
    assert run(["verify", str(pack_dir), "--commercial-safe", "--json"]) == 0
    ver_json = json.loads(capsys.readouterr().out)
    assert ver_json["verified"] is True

