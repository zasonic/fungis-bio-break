"""v0.8.0 test suite: FDA CRL, Orange Book, RSS/REST feeds, migration compiler, live resolution, zero-mock hygiene."""

from __future__ import annotations

import json
import sqlite3
import zipfile
from datetime import date
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

from fungis_bio_break import __version__
from fungis_bio_break.cli import run
from fungis_bio_break.connectors.base import CollectionContext
from fungis_bio_break.connectors.fda_crl import FDACRLArchiveConnector, classify_crl_deficiencies
from fungis_bio_break.connectors.openfda import OpenFDAConnector
from fungis_bio_break.feeds import crawl_feeds, load_feeds
from fungis_bio_break.mcp_server import handle_request
from fungis_bio_break.migrate import compile_migration_bundle
from fungis_bio_break.models import AssertionRecord, Provenance, RunManifest, SourceStatus, TaxonAssertion, utc_now
from fungis_bio_break.pharma.orange_book import import_orange_book_snapshot
from fungis_bio_break.pharma.outcomes import classify_program_outcomes
from fungis_bio_break.pharma.resolution import PharmaceuticalEntityResolver
from fungis_bio_break.pharma.warehouse import ALL_WAREHOUSE_TABLES, PharmaWarehouse
from fungis_bio_break.registry import get_source
from fungis_bio_break.schema_manifest import DEFAULT_MANIFEST_FILENAME
from fungis_bio_break.storage import RunStore
from fungis_bio_break.verify import verify_artifact_dir

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_SYNTHETIC_TOKENS = (
    "TestAgent",
    "Myco Therapeutics",
    "Fungus exemplaris",
    "A0A000TEST",
    "TEST_FUNGI",
    "Example enzyme",
    "Example compound",
    "Foo bar",
    "NCT0777",
    "NCT0888",
    "NCT0999",
    "10.1000/",
    "10.1038/example",
    "mock-pack",
    "fake_execute",
    "fake_pack_execute",
    "example.org",
    "example.com",
)


def _mock_ctx(tmp_path: Path, subdir: str, source_id: str, handler) -> tuple[CollectionContext, httpx.Client, RunStore]:
    store = RunStore(tmp_path / subdir)
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    return CollectionContext(client=client, store=store, source=get_source(source_id), options={}), client, store


def _make_prov(source: str, homepage: str, request_url: str, sha: str | None = "a" * 64) -> Provenance:
    return Provenance(
        source=source,
        source_homepage=homepage,
        request_url=request_url,
        query={"q": "surotomycin"},
        raw_path="raw/capture.json" if sha else None,
        raw_sha256=sha,
        connector_version=__version__,
        license_note="Public domain",
    )


def test_zero_mock_or_dummy_identifiers_across_entire_repo():
    """Enforce zero placeholder/dummy identifiers across src/, registry/, scripts/, and tests/."""

    self_path = Path(__file__).resolve()
    violations: list[str] = []
    exts = {".py", ".yaml", ".yml", ".json"}
    for folder in ("src", "registry", "scripts", "tests"):
        base = ROOT / folder
        for fpath in sorted(base.rglob("*")):
            if not fpath.is_file() or fpath.suffix.lower() not in exts:
                continue
            if fpath.resolve() == self_path:
                continue
            content = fpath.read_text(encoding="utf-8", errors="ignore")
            for token in FORBIDDEN_SYNTHETIC_TOKENS:
                if token in content:
                    violations.append(f"{fpath.relative_to(ROOT)} contains '{token}'")
    assert not violations, "Synthetic/placeholder tokens found:\n" + "\n".join(violations)


def test_openfda_lucene_or_encoding_and_fda_crl_archive_connector(tmp_path: Path):
    # 1. openFDA uses Lucene OR (never literal + encoded as %2B)
    seen_urls: list[str] = []

    def fda_handler(req: httpx.Request) -> httpx.Response:
        seen_urls.append(str(req.url))
        if "drugsfda.json" in str(req.url):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "application_number": "NDA217417",
                            "sponsor_name": "CIDARA THERAPEUTICS",
                            "openfda": {"generic_name": ["REZAFUNGIN"], "brand_name": ["REZZAYO"]},
                            "products": [{"brand_name": "REZZAYO", "marketing_status": "Prescription"}],
                            "submissions": [
                                {
                                    "submission_type": "ORIG",
                                    "submission_number": "1",
                                    "submission_status": "AP",
                                    "submission_status_date": "20230322",
                                }
                            ],
                        }
                    ]
                },
                request=req,
            )
        return httpx.Response(404, json={"error": {"code": "NOT_FOUND"}}, request=req)

    ctx, client, _ = _mock_ctx(tmp_path, "openfda-or", "openfda", fda_handler)
    try:
        res = OpenFDAConnector().lookup("rezafungin", 3, ctx)
    finally:
        client.close()

    assert len(res.records) == 1
    assert res.records[0].attributes["application_number"] == "NDA217417"
    assert any("drugsfda.json" in u for u in seen_urls)
    assert any("label.json" in u for u in seen_urls)
    for url in seen_urls:
        assert "%2B" not in url

    # 2. FDA CRL Archive connector parses NDA 208564 + deficiency categories + HTTP 404 empty
    crl_text = (
        "Complete Response Letter regarding NDA 208564. Facility inspection identified cGMP manufacturing "
        "and sterility deficiencies (Module 3). Additionally, the primary endpoint failed to demonstrate "
        "substantial evidence of efficacy, with missing data requiring statistical sensitivity analysis "
        "and safety toxicity monitoring."
    )
    defs = classify_crl_deficiencies(crl_text)
    def_cats = {d["category"] for d in defs}
    assert {"CMC_MANUFACTURING", "CLINICAL_EFFICACY", "CLINICAL_SAFETY", "BIOSTATISTICS_DESIGN"} <= def_cats

    def crl_handler(req: httpx.Request) -> httpx.Response:
        if "9999999" in str(req.url):
            return httpx.Response(404, json={"error": {"code": "NOT_FOUND"}}, request=req)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "application_number": ["NDA 208564"],
                        "letter_type": "COMPLETE RESPONSE",
                        "letter_date": "07/14/2023",
                        "letter_year": "2023",
                        "approval_status": "Unapproved",
                        "approver_name": "CDER Division Director",
                        "approver_center": ["CDER"],
                        "company_name": "F2G Inc.",
                        "file_name": "NDA208564_CRL_20230714.pdf",
                        "text": crl_text,
                    }
                ]
            },
            request=req,
        )

    crl_ctx, crl_client, _ = _mock_ctx(tmp_path, "fda-crl", "fda-crl-archive", crl_handler)
    try:
        crl_res = FDACRLArchiveConnector().lookup("NDA 208564", 3, crl_ctx)
        empty_res = FDACRLArchiveConnector().lookup("NDA 9999999", 3, crl_ctx)
    finally:
        crl_client.close()

    assert empty_res.records == []
    assert len(crl_res.records) == 1
    crl_rec = crl_res.records[0]
    assert crl_rec.attributes["application_number"] == "NDA208564"
    assert crl_rec.attributes["public_date"] == "2023-07-14"
    assert crl_rec.attributes["letter_date"] == "2023-07-14"

    drug_obj, _ = PharmaceuticalEntityResolver().resolve_drug("olorofim")
    with PharmaWarehouse(tmp_path / "crl_wh.sqlite") as wh:
        wh.upsert_drug(drug_obj)
        # Pre-cutoff redacts 2023-07-14 CRL
        pre_elig, pre_findings = wh.audit_temporal_leakage([crl_rec], date(2023, 1, 1))
        assert pre_elig == []
        assert len(pre_findings) == 1

        counts = wh.ingest_assertion_records([crl_rec], drug_id=drug_obj.drug_id, indication_name="Aspergillosis")
        assert counts["regulatory_documents"] >= 1
        assert wh.conn.execute("SELECT COUNT(*) FROM regulatory_reviews").fetchone()[0] >= 1
        assert wh.conn.execute("SELECT COUNT(*) FROM regulatory_deficiencies").fetchone()[0] >= 4
        assert wh.conn.execute("SELECT COUNT(*) FROM approval_decisions").fetchone()[0] == 0

    outcomes = classify_program_outcomes(drug_obj, [crl_rec], indication="Aspergillosis", as_of_date=date(2024, 1, 1))
    assert {"F09", "F08", "F01", "F02", "F06"} <= set(outcomes[0].codes)


def _build_orange_book_zip(zip_path: Path) -> Path:
    products = (
        "Ingredient~DF;Route~Trade_Name~Applicant~Strength~Appl_Type~Appl_No~Product_No~TE_Code~"
        "Approval_Date~RLD~RS~Type~Applicant_Full_Name\n"
        "REZAFUNGIN ACETATE~INJECTION;INTRAVENOUS~REZZAYO~CIDARA~200MG/VIAL~N~217417~001~~"
        "Mar 22, 2023~Yes~Yes~RX~CIDARA THERAPEUTICS INC\n"
        "NYSTATIN~SUSPENSION;ORAL~NYSTATIN~TEVA~100,000 UNITS/ML~A~061018~001~AA~"
        "Approved Prior to Jan 1, 1982~No~No~RX~TEVA PHARMACEUTICALS USA INC\n"
    )
    patent = (
        "Appl_Type~Appl_No~Product_No~Patent_No~Patent_Expire_Date_Text~Drug_Substance_Flag~"
        "Drug_Product_Flag~Patent_Use_Code~Delist_Flag~Submission_Date\n"
        "N~217417~001~9994613~Oct 22, 2033~Y~Y~U-3552~~Apr 12, 2023\n"
    )
    exclusivity = (
        "Appl_Type~Appl_No~Product_No~Exclusivity_Code~Exclusivity_Date\n"
        "N~217417~001~NCE~Mar 22, 2028\n"
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("products.txt", products)
        zf.writestr("patent.txt", patent)
        zf.writestr("exclusivity.txt", exclusivity)
    return zip_path


def test_fda_orange_book_zip_loader_cli_and_mcp(tmp_path: Path, capsys):
    ob_zip = _build_orange_book_zip(tmp_path / "orange_book.zip")
    wh_path = tmp_path / "ob_wh.sqlite"

    # CLI import filtered to rezafungin with post-approval cutoff
    rc = run(
        [
            "pharma",
            "import-orange-book",
            str(ob_zip),
            "--warehouse",
            str(wh_path),
            "--drug",
            "REZZAYO",
            "--cutoff",
            "2024-01-01",
            "--json",
        ]
    )
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["products_scanned"] == 2
    assert rep["products_ingested"] == 1
    assert rep["patents_linked"] == 1
    assert rep["exclusivities_linked"] == 1
    src_manifest = Path(rep["source_variables_manifest"])
    assert src_manifest.exists()
    manifest_text = src_manifest.read_text(encoding="utf-8")
    assert "products.txt" in manifest_text
    assert "patent_expire_date_text" in manifest_text.lower()

    # Pre-1982 Nystatin survives a 1990 cutoff while 2023 Rezafungin is excluded
    with PharmaWarehouse(tmp_path / "ob_1990.sqlite") as early_wh:
        early_rep = import_orange_book_snapshot(ob_zip, early_wh, prediction_cutoff=date(1990, 1, 1))
        assert early_rep.products_ingested == 1
        assert early_rep.temporal_leakage_findings == 1
        dates = [
            r["public_date"]
            for r in early_wh.conn.execute("SELECT public_date FROM regulatory_documents").fetchall()
        ]
        assert dates == ["1981-12-31"]

    # MCP wrapper
    mcp_res = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "pharma_import_orange_book",
                "arguments": {
                    "snapshot_path": str(ob_zip),
                    "warehouse_path": str(tmp_path / "ob_mcp.sqlite"),
                    "drug_query": "rezafungin",
                },
            },
        }
    )
    assert mcp_res is not None and mcp_res["result"]["isError"] is False
    mcp_data = json.loads(mcp_res["result"]["content"][0]["text"])
    assert mcp_data["products_ingested"] == 1


def test_feeds_rss_atom_rest_delta_crawler_checkpoints_and_verify(tmp_path: Path, capsys):
    feeds = load_feeds()
    assert len(feeds) == 11
    assert run(["feeds", "list"]) == 0
    assert "fda-drugs-whats-new-rss" in capsys.readouterr().out
    assert run(["feeds", "show", "fda-drugs-whats-new-rss"]) == 0
    assert json.loads(capsys.readouterr().out)["protocol"] == "rss_atom"

    mcp_list = handle_request(
        {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "feeds_list", "arguments": {}}}
    )
    assert mcp_list is not None and json.loads(mcp_list["result"]["content"][0]["text"])["count"] == 11

    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>FDA Drugs</title>
      <item>
        <title>Approval of Rezzayo NDA 217417 (NCT03667690)</title>
        <link>https://www.fda.gov/drugs/rezzayo</link>
        <guid>fda-rezzayo-217417</guid>
        <pubDate>Wed, 22 Mar 2023 12:00:00 GMT</pubDate>
        <description><![CDATA[<p>Linked to doi 10.1016/S0140-6736(22)02324-8</p>]]></description>
      </item>
    </channel></rss>"""

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom"><title>Custom Atom</title>
      <entry>
        <id>atom-surotomycin-1</id>
        <title>Surotomycin NCT01597505 update</title>
        <link href="https://clinicaltrials.gov/study/NCT01597505"/>
        <updated>2026-12-01T10:00:00Z</updated>
        <summary>Phase 3 CDI update</summary>
      </entry>
    </feed>"""

    etag_hits: list[str | None] = []

    def feed_handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "transparency/crl.json" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "application_number": ["NDA 208564"],
                            "letter_type": "COMPLETE RESPONSE",
                            "letter_date": "07/14/2023",
                            "company_name": "F2G Inc.",
                            "file_name": "NDA208564_CRL.pdf",
                            "text": "Facility manufacturing inspection deficiency.",
                        }
                    ]
                },
                request=req,
            )
        if "fda.gov" in url:
            inm = req.headers.get("If-None-Match")
            etag_hits.append(inm)
            if inm == '"v1-etag"':
                return httpx.Response(304, headers={"ETag": '"v1-etag"'}, request=req)
            return httpx.Response(
                200,
                text=rss_xml,
                headers={"Content-Type": "application/rss+xml", "ETag": '"v1-etag"'},
                request=req,
            )
        if "custom-atom.nih.gov" in url:
            return httpx.Response(200, text=atom_xml, headers={"Content-Type": "application/atom+xml"}, request=req)
        if "clinicaltrials.gov/api/v2/studies" in url:
            return httpx.Response(
                200,
                json={
                    "studies": [
                        {
                            "protocolSection": {
                                "identificationModule": {"nctId": "NCT03667690", "briefTitle": "ReSTORE Phase 3"},
                                "statusModule": {
                                    "overallStatus": "COMPLETED",
                                    "studyFirstPostDateStruct": {"date": "2018-09-12"},
                                },
                                "armsInterventionsModule": {
                                    "interventions": [{"type": "DRUG", "name": "Rezafungin"}]
                                },
                            }
                        }
                    ],
                    "nextPageToken": "tok-2",
                },
                request=req,
            )
        if "europepmc" in url:
            return httpx.Response(
                200,
                json={
                    "nextCursorMark": "cur-2",
                    "resultList": {
                        "result": [
                            {
                                "id": "28480267",
                                "pmid": "28480267",
                                "doi": "10.1093/ofid/ofw275",
                                "title": "Surotomycin Phase 3",
                                "firstPublicationDate": "2017-04-01",
                            }
                        ]
                    },
                },
                request=req,
            )
        raise AssertionError(f"Unexpected URL: {url}")

    ckpt_file = tmp_path / "feeds" / "ckpt.json"
    wh_path = tmp_path / "feeds" / "wh.sqlite"
    target_ids = [
        "fda-drugs-whats-new-rss",
        "ctgov-delta-api",
        "openfda-crl-delta-api",
        "europe-pmc-microbial-pharma-delta",
    ]
    with httpx.Client(transport=httpx.MockTransport(feed_handler)) as client:
        with PharmaWarehouse(wh_path) as wh:
            rdir1, rep1 = crawl_feeds(
                target_ids,
                custom_urls=["https://custom-atom.nih.gov/feed.xml"],
                since=date(2026, 1, 1),
                limit=5,
                checkpoint_file=ckpt_file,
                output_root=tmp_path / "feeds" / "runs",
                warehouse=wh,
                client=client,
            )
    assert rep1.total_new_records == 5
    assert rep1.warehouse_ingested_records == 3  # ctgov + fda-crl + europe-pmc (RSS/Atom feed_items skipped)
    assert (rdir1 / DEFAULT_MANIFEST_FILENAME).exists()
    ver = verify_artifact_dir(rdir1)
    assert ver.verified is True

    # Second crawl uses ETag 304 + seen_ids deduplication -> 0 new records
    with httpx.Client(transport=httpx.MockTransport(feed_handler)) as client:
        _, rep2 = crawl_feeds(
            target_ids,
            custom_urls=["https://custom-atom.nih.gov/feed.xml"],
            since=date(2026, 1, 1),
            limit=5,
            checkpoint_file=ckpt_file,
            output_root=tmp_path / "feeds" / "runs",
            client=client,
        )
    assert rep2.total_new_records == 0
    assert rep2.total_skipped_seen == 4  # fda RSS returned 304; other 4 deduplicated via seen_ids
    assert any(st.status == "not_modified" for st in rep2.statuses)
    assert '"v1-etag"' in etag_hits

    # Reset checkpoint re-ingests everything
    with httpx.Client(transport=httpx.MockTransport(feed_handler)) as client:
        _, rep3 = crawl_feeds(
            ["fda-drugs-whats-new-rss"],
            limit=5,
            checkpoint_file=ckpt_file,
            reset_checkpoint=True,
            output_root=tmp_path / "feeds" / "runs",
            client=client,
        )
    assert rep3.total_new_records == 1


def test_dynamic_live_drug_resolution_and_discordant_noninferiority_outcomes(tmp_path: Path, monkeypatch):
    # 1. Dynamic resolution for an uncataloged antibiotic (cefiderocol / Fetroja / NDA209445)
    def replay_execute(operation, sources, identifier, *, limit, output_root: Path, options=None):
        sid = sources[0]
        run_dir = output_root / f"live-{sid}"
        store = RunStore(run_dir)
        prov = _make_prov(sid, "https://rxnav.nlm.nih.gov", f"https://rxnav.nlm.nih.gov/{sid}")
        recs: list[AssertionRecord] = []
        if sid == "rxnorm":
            recs.append(
                AssertionRecord(
                    record_id="rxnorm:2261963",
                    source="rxnorm",
                    source_record_id="2261963",
                    record_type="drug_concept",
                    title="cefiderocol",
                    attributes={"rxcui": "2261963", "brand_names": ["Fetroja"], "synonyms": ["S-649266"]},
                    provenance=prov,
                )
            )
        elif sid == "chembl":
            recs.append(
                AssertionRecord(
                    record_id="chembl:CHEMBL3989755",
                    source="chembl",
                    source_record_id="CHEMBL3989755",
                    record_type="molecule",
                    title="CEFIDEROCOL",
                    attributes={"molecule_chembl_id": "CHEMBL3989755", "inchikey": "VJQOFLKBYBOKSH-UHFFFAOYSA-N"},
                    provenance=prov,
                )
            )
        elif sid == "pubchem":
            recs.append(
                AssertionRecord(
                    record_id="pubchem:77843966",
                    source="pubchem",
                    source_record_id="77843966",
                    record_type="compound",
                    title="Cefiderocol",
                    attributes={"cid": "77843966", "inchikey": "VJQOFLKBYBOKSH-UHFFFAOYSA-N"},
                    provenance=prov,
                )
            )
        elif sid == "openfda":
            recs.append(
                AssertionRecord(
                    record_id="openfda:NDA209445",
                    source="openfda",
                    source_record_id="NDA209445",
                    record_type="fda_approval",
                    title="FETROJA (NDA209445)",
                    attributes={"application_number": "NDA209445", "brand_names": ["FETROJA"]},
                    provenance=prov,
                )
            )
        store.write_records(recs)
        now = utc_now()
        manifest = RunManifest(
            run_id=f"live-{sid}",
            tool_version=__version__,
            command=f"lookup {sid} {identifier}",
            query={"id": identifier},
            started_at=now,
            completed_at=now,
            record_count=len(recs),
            statuses=[SourceStatus(source=sid, status="success", complete=True, query={}, record_count=len(recs))],
            raw_files=[],
            retrieval_events=[],
            output_files=["records.jsonl", "manifest.json"],
            limitations=[],
        )
        store.write_manifest(manifest)
        return run_dir, manifest

    monkeypatch.setattr("fungis_bio_break.runner.execute", replay_execute)
    drug_live, amb = PharmaceuticalEntityResolver().resolve_drug(
        "cefiderocol", resolve_live=True, output_root=tmp_path / "live-res"
    )
    assert amb == []
    assert drug_live.resolution_method == "deterministic_id"
    assert drug_live.rxcui == "2261963"
    assert drug_live.chembl_id == "CHEMBL3989755"
    assert drug_live.pubchem_cid == "77843966"
    assert "NDA209445" in drug_live.fda_application_numbers
    assert "Fetroja" in drug_live.brand_names

    mcp_res = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {"name": "pharma_resolve_drug", "arguments": {"query": "cefiderocol", "resolve_live": True}},
        }
    )
    assert mcp_res is not None and mcp_res["result"]["isError"] is False
    assert json.loads(mcp_res["result"]["content"][0]["text"])["drug"]["chembl_id"] == "CHEMBL3989755"

    # 2. Surotomycin discordant Phase 3 trials NCT01597505 (fail NI) vs NCT01598311 (meet NI) + PMID 28480267
    prov_ct = _make_prov("clinicaltrials-gov", "https://clinicaltrials.gov", "https://clinicaltrials.gov/api/v2/studies")
    t_fail = AssertionRecord(
        record_id="clinicaltrials-gov:NCT01597505",
        source="clinicaltrials-gov",
        source_record_id="NCT01597505",
        record_type="clinical_trial",
        title="Surotomycin vs Vancomycin Phase 3 (NCT01597505)",
        attributes={
            "nct_id": "NCT01597505",
            "overall_status": "COMPLETED",
            "first_post_date": "2012-05-11",
            "has_results": True,
            "outcome_measures": [
                {
                    "type": "PRIMARY",
                    "title": "Clinical Response at End of Treatment",
                    "analyses": [
                        {
                            "non_inferiority_type": "NON_INFERIORITY",
                            "non_inferiority_comment": "Lower bound of 95% CI must be ≥ -10%",
                            "ci_lower": -11.0,
                            "ci_upper": 1.9,
                            "statistically_significant_005": None,
                        }
                    ],
                }
            ],
        },
        provenance=prov_ct,
    )
    t_meet = AssertionRecord(
        record_id="clinicaltrials-gov:NCT01598311",
        source="clinicaltrials-gov",
        source_record_id="NCT01598311",
        record_type="clinical_trial",
        title="Surotomycin vs Vancomycin Phase 3 (NCT01598311)",
        attributes={
            "nct_id": "NCT01598311",
            "overall_status": "COMPLETED",
            "first_post_date": "2012-05-11",
            "has_results": True,
            "outcome_measures": [
                {
                    "type": "PRIMARY",
                    "title": "Clinical Response at End of Treatment",
                    "analyses": [
                        {
                            "non_inferiority_type": "NON_INFERIORITY",
                            "non_inferiority_comment": "Lower bound of 95% CI must be > -10%",
                            "ci_lower": -4.9,
                            "ci_upper": 7.6,
                            "statistically_significant_005": None,
                        }
                    ],
                }
            ],
        },
        provenance=prov_ct,
    )
    pub_fail = AssertionRecord(
        record_id="pubmed:28480267",
        source="pubmed",
        source_record_id="28480267",
        record_type="publication",
        title="Safety and Efficacy of Surotomycin vs Vancomycin",
        attributes={
            "pmid": "28480267",
            "linked_nct_id": "NCT01597505",
            "abstract": (
                "Surotomycin failed to meet the criteria for noninferiority versus vancomycin "
                "for the primary and key secondary endpoints in this trial."
            ),
        },
        provenance=_make_prov("pubmed", "https://pubmed.ncbi.nlm.nih.gov", "https://eutils.ncbi.nlm.nih.gov"),
    )
    suro, _ = PharmaceuticalEntityResolver().resolve_drug("surotomycin")
    outcomes = classify_program_outcomes(
        suro,
        [t_fail, t_meet, pub_fail],
        indication="Clostridioides difficile Infection",
        as_of_date=date(2025, 1, 1),
    )
    codes = set(outcomes[0].codes)
    assert {"S01", "S02", "F01", "F06", "F10", "U03"} <= codes


def test_database_migration_compiler_cli_and_mcp(tmp_path: Path, capsys):
    # 1. Build a PharmaWarehouse SQLite DB + a RunStore bundle with TaxonAssertion
    wh_path = tmp_path / "source_wh.sqlite"
    drug_obj, _ = PharmaceuticalEntityResolver().resolve_drug("rezafungin")
    with PharmaWarehouse(wh_path) as wh:
        wh.upsert_drug(drug_obj)
        wh.record_audit_event("seed_drug", "migration_test", "drugs", drug_obj.drug_id, {"source": "catalog"})

    run_dir = tmp_path / "runs" / "gbif-pleurotus"
    store = RunStore(run_dir)
    raw = store.save_raw("gbif", "match", "https://api.gbif.org/v1/species/match", b'{"usageKey":"2526530"}')
    rec = AssertionRecord(
        record_id="gbif:2526530",
        source="gbif",
        source_record_id="2526530",
        record_type="taxon",
        title="Pleurotus ostreatus",
        taxa=[TaxonAssertion(scientific_name="Pleurotus ostreatus", source="gbif", gbif_usage_key="2526530")],
        provenance=_make_prov("gbif", "https://www.gbif.org", "https://api.gbif.org/v1/species/match", raw["sha256"]),
    )
    store.write_records([rec])
    st = [SourceStatus(source="gbif", status="success", complete=True, query={}, record_count=1)]
    store.write_statuses(st)
    now = utc_now()
    store.write_manifest(
        RunManifest(
            run_id="gbif-pleurotus",
            tool_version=__version__,
            command="resolve Pleurotus ostreatus",
            query={"name": "Pleurotus ostreatus"},
            started_at=now,
            completed_at=now,
            record_count=1,
            statuses=st,
            raw_files=store.raw_files,
            retrieval_events=store.retrieval_events,
            output_files=["records.jsonl", "statuses.json", "manifest.json"],
            limitations=[],
        )
    )

    out_dir = tmp_path / "migrated"
    rc = run(["migrate", str(wh_path), str(run_dir), "--output-dir", str(out_dir), "--dialect", "all", "--json"])
    assert rc == 0
    mig_data = json.loads(capsys.readouterr().out)
    assert mig_data["foreign_key_violations"] == 0
    assert mig_data["sqlite_sources_merged"] == 1
    assert mig_data["run_bundles_merged"] == 1
    assert not any(t["table_name"].startswith("evidence_fts") for t in mig_data["tables"])

    # Validate migration_manifest.json against exported JSON Schema
    schema = json.loads((ROOT / "schemas/migration-bundle-manifest.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(json.loads((out_dir / "migration_manifest.json").read_text("utf-8")))

    # Verify consolidated.sqlite contains all 38 warehouse tables + assertion_records + taxon_assertions
    conn = sqlite3.connect(str(out_dir / "consolidated.sqlite"))
    try:
        tbls = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert set(ALL_WAREHOUSE_TABLES) <= tbls
        assert {"assertion_records", "taxon_assertions"} <= tbls
        assert conn.execute("SELECT COUNT(*) FROM drugs").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM assertion_records").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM taxon_assertions").fetchone()[0] == 1
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()

    # Verify PostgreSQL + pgvector DDL, \copy order, CSVs, and variables_schema.txt
    pg_ddl = (out_dir / "postgres_pgvector_schema.sql").read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector;" in pg_ddl
    assert "vector(768)" in pg_ddl
    assert "USING hnsw" in pg_ddl
    copy_sql = (out_dir / "postgres_copy_load.sql").read_text(encoding="utf-8")
    assert copy_sql.index('"assertion_records"') < copy_sql.index('"taxon_assertions"')
    assert (out_dir / "tables" / "drugs.csv").exists()
    assert (out_dir / "variables_schema.txt").exists()

    # MCP wrapper check
    mcp_mig = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {
                "name": "compile_database_migration",
                "arguments": {"targets": [str(wh_path)], "output_dir": str(tmp_path / "migrated-mcp")},
            },
        }
    )
    assert mcp_mig is not None and mcp_mig["result"]["isError"] is False
    # Direct API smoke
    rep_direct = compile_migration_bundle([run_dir], output_dir=tmp_path / "migrated-direct", dialect="sqlite")
    assert rep_direct.postgres_schema_sql is None
