"""Offline unit and integration tests for v0.7.0:
- Automatic `.txt` variable, column, and schema consolidation manifests across all database pulls
- Deep ClinicalTrials.gov `resultsSection.outcomeMeasuresModule` and PubMed `efetch.fcgi` XML parsing
- Bitemporal AACT pipe-delimited `.zip` and directory bulk snapshot loader into `PharmaWarehouse`
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import date
from pathlib import Path

import httpx

from fungis_bio_break.cli import run
from fungis_bio_break.connectors.base import CollectionContext
from fungis_bio_break.connectors.clinicaltrials_gov import ClinicalTrialsGovConnector, parse_pvalue_string
from fungis_bio_break.connectors.pubmed import PubMedConnector, parse_pubmed_efetch_xml
from fungis_bio_break.export import export_frictionless, export_rocrate, export_tabular
from fungis_bio_break.fetch import fetch_recipe
from fungis_bio_break.mcp_server import handle_request
from fungis_bio_break.models import AssertionRecord, Provenance, RunManifest, SourceStatus, utc_now
from fungis_bio_break.pharma.aact_loader import import_aact_snapshot
from fungis_bio_break.pharma.extraction import extract_picots_from_records
from fungis_bio_break.pharma.outcomes import classify_program_outcomes
from fungis_bio_break.pharma.resolution import PharmaceuticalEntityResolver
from fungis_bio_break.pharma.warehouse import PharmaWarehouse
from fungis_bio_break.registry import get_source
from fungis_bio_break.schema_manifest import (
    DEFAULT_MANIFEST_FILENAME,
    VARIABLES_MANIFEST_HEADER,
    generate_variables_manifest,
    write_pack_variables_manifest,
    write_run_variables_manifest,
)
from fungis_bio_break.storage import RunStore
from fungis_bio_break.verify import verify_artifact_dir


def _mock_ctx(tmp_path: Path, name: str, source_id: str, handler) -> tuple[CollectionContext, httpx.Client, RunStore]:
    store = RunStore(tmp_path / name)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    ctx = CollectionContext(client=client, store=store, source=get_source(source_id))
    return ctx, client, store


SAMPLE_PUBMED_EFETCH_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation Status="MEDLINE">
      <PMID Version="1">28480267</PMID>
      <Article>
        <ArticleTitle>Randomized Phase 3 Study of Investigational Antifungal Agent</ArticleTitle>
        <Abstract>
          <AbstractText Label="BACKGROUND" NlmCategory="BACKGROUND">Evaluated efficacy in 200 adults.</AbstractText>
          <AbstractText Label="METHODS" NlmCategory="METHODS"> Oral 200 mg daily vs comparator.</AbstractText>
          <AbstractText Label="RESULTS" NlmCategory="RESULTS">
            Clinical response occurred in 42/100 (42.0%) vs 45/100 (45.0%); the trial did not meet
            the primary endpoint and showed no statistically significant difference (p=0.67).
          </AbstractText>
          <AbstractText Label="CONCLUSIONS" NlmCategory="CONCLUSIONS">Primary endpoint was not met.</AbstractText>
        </Abstract>
        <DataBankList CompleteYN="Y">
          <DataBank>
            <DataBankName>ClinicalTrials.gov</DataBankName>
            <AccessionNumberList>
              <AccessionNumber>NCT01597505</AccessionNumber>
            </AccessionNumberList>
          </DataBank>
        </DataBankList>
        <GrantList CompleteYN="Y">
          <Grant><Agency>NIAID NIH HHS</Agency></Grant>
        </GrantList>
      </Article>
      <MeshHeadingList>
        <MeshHeading><DescriptorName>Anti-Bacterial Agents</DescriptorName></MeshHeading>
      </MeshHeadingList>
      <ChemicalList>
        <Chemical><NameOfSubstance>Surotomycin</NameOfSubstance></Chemical>
      </ChemicalList>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""


SAMPLE_CTGOV_STUDY_FAILED_RESULTS = {
    "protocolSection": {
        "identificationModule": {
            "nctId": "NCT01597505",
            "briefTitle": "A Phase 3 Study of Surotomycin Versus Vancomycin in Clostridium difficile Infection",
            "officialTitle": "Randomized Double-Blind Phase 3 Trial of Surotomycin vs Vancomycin",
        },
        "statusModule": {
            "overallStatus": "COMPLETED",
            "startDateStruct": {"date": "2012-05-01"},
            "primaryCompletionDateStruct": {"date": "2014-08-15"},
            "completionDateStruct": {"date": "2014-11-01"},
            "studyFirstPostDateStruct": {"date": "2012-05-11"},
            "resultsFirstPostDateStruct": {"date": "2016-06-15"},
            "lastUpdatePostDateStruct": {"date": "2016-06-15"},
        },
        "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Cubist Pharmaceuticals LLC"}},
        "designModule": {
            "studyType": "INTERVENTIONAL",
            "phases": ["PHASE3"],
            "designInfo": {
                "allocation": "RANDOMIZED",
                "interventionModel": "PARALLEL",
                "primaryPurpose": "TREATMENT",
                "maskingInfo": {"masking": "DOUBLE"},
            },
            "enrollmentInfo": {"count": 570, "type": "ACTUAL"},
        },
        "conditionsModule": {"conditions": ["Clostridioides difficile Infection"]},
        "armsInterventionsModule": {
            "armGroups": [
                {"label": "Surotomycin Regimen", "type": "EXPERIMENTAL", "interventionNames": ["Drug: Surotomycin"]},
                {"label": "Vancomycin Control", "type": "ACTIVE_COMPARATOR", "interventionNames": ["Drug: Vancomycin"]},
            ],
            "interventions": [
                {"type": "DRUG", "name": "Surotomycin", "description": "250 mg BID"},
                {"type": "DRUG", "name": "Vancomycin", "description": "125 mg QID"},
            ],
        },
        "outcomesModule": {
            "primaryOutcomes": [{"measure": "Day 14 Global Clinical Response", "timeFrame": "Day 14"}],
            "secondaryOutcomes": [{"measure": "Day 30 All-Cause Mortality", "timeFrame": "Day 30"}],
        },
        "eligibilityModule": {"sex": "ALL", "minimumAge": "18 Years", "maximumAge": "85 Years"},
        "descriptionModule": {"briefSummary": "Randomized comparison of 200 mg daily regimen."},
    },
    "hasResults": True,
    "resultsSection": {
        "outcomeMeasuresModule": {
            "outcomeMeasures": [
                {
                    "type": "PRIMARY",
                    "title": "Day 14 Global Clinical Response",
                    "timeFrame": "Day 14",
                    "paramType": "NUMBER",
                    "unitOfMeasure": "percentage of participants",
                    "groups": [
                        {"id": "OG000", "title": "Experimental Regimen"},
                        {"id": "OG001", "title": "Active Control"},
                    ],
                    "denoms": [
                        {
                            "units": "Participants",
                            "counts": [
                                {"groupId": "OG000", "value": "100"},
                                {"groupId": "OG001", "value": "100"},
                            ],
                        }
                    ],
                    "classes": [
                        {
                            "categories": [
                                {
                                    "measurements": [
                                        {
                                            "groupId": "OG000",
                                            "value": "42.0",
                                            "lowerLimit": "32.3",
                                            "upperLimit": "52.3",
                                        },
                                        {
                                            "groupId": "OG001",
                                            "value": "45.0",
                                            "lowerLimit": "35.1",
                                            "upperLimit": "55.3",
                                        },
                                    ]
                                }
                            ]
                        }
                    ],
                    "analyses": [
                        {
                            "groupIds": ["OG000", "OG001"],
                            "testedNonInferiority": True,
                            "nonInferiorityType": "NON_INFERIORITY",
                            "nonInferiorityComment": "Did not meet prespecified 10% non-inferiority margin",
                            "pValue": "0.67",
                            "statisticalMethod": "Cochran-Mantel-Haenszel",
                            "paramType": "Risk Difference (RD)",
                            "paramValue": "-3.0",
                            "ciPctValue": "95",
                            "ciLowerLimit": "-16.7",
                            "ciUpperLimit": "10.7",
                        }
                    ],
                }
            ]
        },
        "adverseEventsModule": {
            "eventGroups": [
                {
                    "id": "EG000",
                    "title": "Experimental Regimen",
                    "seriousNumAffected": 12,
                    "seriousNumAtRisk": 100,
                    "otherNumAffected": 31,
                    "otherNumAtRisk": 100,
                    "deathsNumAffected": 4,
                    "deathsNumAtRisk": 100,
                }
            ]
        },
    },
}


def test_pvalue_parser_deep_ctgov_results_and_pubmed_efetch_xml(tmp_path: Path):
    assert parse_pvalue_string("<0.001") == (0.001, "<")
    assert parse_pvalue_string("= 0.042") == (0.042, "=")
    assert parse_pvalue_string(">0.05") == (0.05, ">")
    assert parse_pvalue_string("not-a-p") == (None, None)

    parsed_xml = parse_pubmed_efetch_xml(SAMPLE_PUBMED_EFETCH_XML)
    assert "28480267" in parsed_xml
    assert parsed_xml["28480267"]["referenced_nct_ids"] == ["NCT01597505"]
    assert "RESULTS" in parsed_xml["28480267"]["abstract_sections"]
    assert parsed_xml["28480267"]["mesh_headings"] == ["Anti-Bacterial Agents"]
    assert parsed_xml["28480267"]["chemicals"] == ["Surotomycin"]

    # 1. Offline ClinicalTrials.gov v2 replay returning deep resultsSection
    def ct_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=SAMPLE_CTGOV_STUDY_FAILED_RESULTS, request=req)

    ct_ctx, ct_client, ct_store = _mock_ctx(tmp_path, "ct-deep", "clinicaltrials-gov", ct_handler)
    try:
        ct_res = ClinicalTrialsGovConnector().lookup("NCT01597505", 1, ct_ctx)
    finally:
        ct_client.close()

    assert len(ct_res.records) == 1
    ct_rec = ct_res.records[0]
    oms = ct_rec.attributes["outcome_measures"]
    assert len(oms) == 1
    assert oms[0]["type"] == "PRIMARY"
    assert oms[0]["groups"][0]["denominator"] == 100
    assert oms[0]["groups"][0]["measurements"][0]["numeric_value"] == 42.0
    assert oms[0]["analyses"][0]["p_value_numeric"] == 0.67
    assert oms[0]["analyses"][0]["statistically_significant_005"] is False
    assert ct_rec.attributes["adverse_event_summary"][0]["serious_num_affected"] == 12

    # 2. Offline PubMed replay returning esummary JSON + efetch XML
    def pm_handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "efetch.fcgi" in url:
            return httpx.Response(
                200,
                text=SAMPLE_PUBMED_EFETCH_XML,
                headers={"Content-Type": "application/xml"},
                request=req,
            )
        return httpx.Response(
            200,
            json={
                "result": {
                    "28480267": {
                        "uid": "28480267",
                        "title": "Randomized Phase 3 Study of Surotomycin vs Vancomycin",
                        "pubdate": "2017 Apr",
                        "source": "Open Forum Infectious Diseases",
                        "pubtype": ["Journal Article", "Randomized Controlled Trial"],
                        "articleids": [{"idtype": "doi", "value": "10.1093/ofid/ofw275"}],
                    }
                }
            },
            request=req,
        )

    pm_ctx, pm_client, pm_store = _mock_ctx(tmp_path, "pm-xml", "pubmed", pm_handler)
    try:
        pm_res = PubMedConnector().lookup("pmid:28480267", 1, pm_ctx)
    finally:
        pm_client.close()

    assert len(pm_res.records) == 1
    pm_rec = pm_res.records[0]
    # NCT01597505 was NOT in the title — recovered from efetch XML DataBankList!
    assert pm_rec.attributes["linked_nct_id"] == "NCT01597505"
    assert "42/100 (42.0%)" in pm_rec.attributes["abstract"]
    assert pm_rec.provenance.raw_path is not None and pm_rec.provenance.raw_path.endswith(".xml")

    # Verify RunStore bundle with XML raw file + variables_schema.txt passes fbb verify!
    rec_f = pm_store.write_records(pm_res.records)
    st_list = [
        SourceStatus(
            source="pubmed",
            status="success",
            complete=True,
            query={"id": "28480267"},
            record_count=1,
            request_urls=pm_res.request_urls,
        )
    ]
    st_f = pm_store.write_statuses(st_list)
    now = utc_now()
    pm_manifest = RunManifest(
        run_id="pm-xml-run",
        tool_version="0.8.0",
        command="lookup 28480267",
        query={"id": "28480267"},
        started_at=now,
        completed_at=now,
        record_count=1,
        statuses=st_list,
        raw_files=pm_store.raw_files,
        retrieval_events=pm_store.retrieval_events,
        output_files=[rec_f, st_f, DEFAULT_MANIFEST_FILENAME, "manifest.json"],
        limitations=[],
    )
    pm_store.write_manifest(pm_manifest)
    var_txt = write_run_variables_manifest(pm_store.run_dir, manifest=pm_manifest, records=pm_res.records)
    assert var_txt.exists()
    var_body = var_txt.read_text(encoding="utf-8")
    assert VARIABLES_MANIFEST_HEADER in var_body
    assert "attributes.abstract_sections.RESULTS" in var_body
    assert "PubmedArticleSet/PubmedArticle/MedlineCitation/Article/Abstract/AbstractText" in var_body

    v_rep = verify_artifact_dir(pm_store.run_dir)
    assert v_rep.verified is True
    assert v_rep.sha256_verified_files == 2  # both esummary .json and efetch .xml verified!

    # 3. PICOTS extraction captures arm denominators, p-values, and linked PubMed abstract ratios
    picots_list = extract_picots_from_records(
        [ct_rec, pm_rec],
        drug_id="drug:surotomycin",
        indication="Clostridioides difficile Infection",
    )
    assert len(picots_list) == 1
    meas = picots_list[0].measurements
    assert any(m.p_value == 0.67 and m.ci_lower == -16.7 and m.ci_upper == 10.7 for m in meas)
    assert any(m.denominator == 100 and m.normalized_value == 0.42 for m in meas)
    assert any(m.source_id == "pubmed:28480267" and m.events == 42 and m.denominator == 100 for m in meas)

    # 4. Outcome classification detects F01 + F06 on COMPLETED trial from structured p=0.67 & abstract
    drug_obj, _ = PharmaceuticalEntityResolver().resolve_drug("Surotomycin")
    outcomes = classify_program_outcomes(
        drug_obj,
        [ct_rec, pm_rec],
        indication="Clostridioides difficile Infection",
        as_of_date=date(2025, 1, 1),
    )
    assert {"S02", "F01", "F06"} <= set(outcomes[0].codes)

    # 5. Temporal cutoff BEFORE resultsFirstPostDate (2015-06-01 < 2016-06-15) redacts outcome_measures!
    with PharmaWarehouse(tmp_path / "cutoff_wh.sqlite") as wh:
        eligible, findings = wh.audit_temporal_leakage([ct_rec, pm_rec], date(2015, 6, 1))
        assert len(eligible) == 1  # pm_rec (2017 Apr) excluded; ct_rec (first_post 2012-05-11) retained but redacted!
        assert eligible[0].attributes["has_results"] is False
        assert eligible[0].attributes["outcome_measures"] == []
        assert eligible[0].attributes["adverse_event_summary"] == []
        cats = {f.leakage_category for f in findings}
        assert {"post_cutoff_clinical_results", "post_cutoff_publication"} <= cats

        # At 2015-06-01 cutoff, redacted trial must NOT leak F01/F06!
        pre_outcomes = classify_program_outcomes(
            drug_obj,
            eligible,
            indication="Clostridioides difficile Infection",
            as_of_date=date(2015, 6, 1),
        )
        assert not any(c.startswith("F") for c in pre_outcomes[0].codes)

        # Ingest unredacted post-results record and confirm clinical_observations rows + warehouse_variables.txt
        wh.upsert_drug(drug_obj)
        wh.ingest_assertion_records(
            [ct_rec, pm_rec], drug_id=drug_obj.drug_id, indication_name="Clostridioides difficile Infection"
        )
        obs_rows = wh.conn.execute("SELECT * FROM clinical_observations").fetchall()
        assert len(obs_rows) == 3  # 2 arm measurements + 1 CMH statistical analysis with p=0.67
        assert any(r["p_value"] == 0.67 for r in obs_rows)

    wh_var_file = tmp_path / "cutoff_wh_variables.txt"
    assert wh_var_file.exists()
    wh_var_text = wh_var_file.read_text(encoding="utf-8")
    assert "# TABLE / ENTITY: clinical_observations" in wh_var_text
    assert "FK -> clinical_trials(clinical_trial_id)" in wh_var_text


def _build_sample_aact_zip(zip_path: Path) -> Path:
    studies_txt = (
        "nct_id|study_first_posted_date|results_first_posted_date|last_update_posted_date|"
        "start_date|primary_completion_date|completion_date|study_type|brief_title|official_title|"
        "overall_status|phase|enrollment|enrollment_type|why_stopped\n"
        "NCT03667690|2018-09-12|2023-05-10|2023-06-01|2018-10-01|2022-04-01|2022-05-01|"
        "INTERVENTIONAL|ReSTORE Phase 3 Rezafungin Study|Randomized Phase 3 Study of Rezafungin|"
        "COMPLETED|PHASE3|199|ACTUAL|\n"
        "NCT04368559|2020-04-30||2024-06-01|2020-06-01|||INTERVENTIONAL|"
        "ReSPECT Phase 3 Prophylaxis Study of Rezafungin|Phase 3 Prophylaxis Study|ACTIVE_NOT_RECRUITING|"
        "PHASE3|462|ESTIMATED|\n"
    )
    interventions_txt = (
        "id|nct_id|intervention_type|name|description\n"
        "1|NCT03667690|DRUG|Rezafungin|400 mg Week 1 then 200 mg weekly\n"
        "2|NCT03667690|DRUG|Caspofungin|70 mg loading then 50 mg daily\n"
        "3|NCT04368559|DRUG|Rezafungin|200 mg weekly\n"
    )
    conditions_txt = (
        "id|nct_id|name|downcase_name\n"
        "10|NCT03667690|Candidemia|candidemia\n"
        "11|NCT04368559|Invasive Fungal Disease|invasive fungal disease\n"
    )
    sponsors_txt = (
        "id|nct_id|agency_class|lead_or_collaborator|name\n"
        "20|NCT03667690|INDUSTRY|lead|Cidara Therapeutics\n"
    )
    designs_txt = (
        "id|nct_id|allocation|intervention_model|primary_purpose|masking\n"
        "30|NCT03667690|RANDOMIZED|PARALLEL|TREATMENT|DOUBLE\n"
    )
    result_groups_txt = (
        "id|nct_id|ctgov_group_code|result_type|title|description\n"
        "40|NCT03667690|OG000|Outcome|Rezafungin|Weekly IV\n"
        "41|NCT03667690|OG001|Outcome|Caspofungin|Daily IV\n"
    )
    outcomes_txt = (
        "id|nct_id|outcome_type|title|description|time_frame|population|units|param_type|dispersion_type\n"
        "500|NCT03667690|PRIMARY|Day 14 Global Cure|Clinical and mycological cure|Day 14|mITT|"
        "percentage of participants|NUMBER|95% Confidence Interval\n"
    )
    outcome_counts_txt = (
        "id|nct_id|outcome_id|ctgov_group_code|scope|units|count\n"
        "600|NCT03667690|500|OG000|Measure|Participants|93\n"
        "601|NCT03667690|500|OG001|Measure|Participants|94\n"
    )
    outcome_measurements_txt = (
        "id|nct_id|outcome_id|ctgov_group_code|classification|category|title|units|param_type|"
        "param_value|param_value_num|dispersion_value_num|dispersion_lower_limit|dispersion_upper_limit\n"
        "700|NCT03667690|500|OG000|||Global Cure|percentage of participants|NUMBER|59.1|59.1||48.5|69.2\n"
        "701|NCT03667690|500|OG001|||Global Cure|percentage of participants|NUMBER|60.6|60.6||50.0|70.6\n"
    )
    outcome_analyses_txt = (
        "id|nct_id|outcome_id|non_inferiority_type|non_inferiority_description|param_type|param_value|"
        "p_value|p_value_modifier|p_value_description|ci_n_sides|ci_percent|ci_lower_limit|ci_upper_limit|"
        "method|method_description|groups_description\n"
        "800|NCT03667690|500|NON_INFERIORITY|Met 20% non-inferiority margin|Treatment Difference|-1.5|"
        "0.004|<||TWO_SIDED|95|-15.4|12.5|Stratified Miettinen-Nurminen||Rezafungin vs Caspofungin\n"
    )

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        prefix = "20261201_pipe-delimited-export"
        zf.writestr(f"{prefix}/studies.txt", studies_txt)
        zf.writestr(f"{prefix}/interventions.txt", interventions_txt)
        zf.writestr(f"{prefix}/conditions.txt", conditions_txt)
        zf.writestr(f"{prefix}/sponsors.txt", sponsors_txt)
        zf.writestr(f"{prefix}/designs.txt", designs_txt)
        zf.writestr(f"{prefix}/result_groups.txt", result_groups_txt)
        zf.writestr(f"{prefix}/outcomes.txt", outcomes_txt)
        zf.writestr(f"{prefix}/outcome_counts.txt", outcome_counts_txt)
        zf.writestr(f"{prefix}/outcome_measurements.txt", outcome_measurements_txt)
        zf.writestr(f"{prefix}/outcome_analyses.txt", outcome_analyses_txt)
    return zip_path


def test_aact_zip_loader_bitemporal_cutoff_and_companion_variable_manifests(tmp_path: Path, capsys):
    aact_zip = _build_sample_aact_zip(tmp_path / "aact_sample.zip")
    wh_path = tmp_path / "aact_wh.sqlite"

    # 1. Historical cutoff at 2024-01-01 includes both NCT03667690 (with 2023 results) and NCT04368559 (2020)
    rc = run(
        [
            "pharma",
            "import-aact",
            str(aact_zip),
            "--warehouse",
            str(wh_path),
            "--drug",
            "CD101",  # resolves deterministically to drug:rezafungin!
            "--cutoff",
            "2024-01-01",
            "--json",
        ]
    )
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["studies_scanned"] == 2
    assert report["studies_matched"] == 2
    assert report["studies_ingested"] == 2
    assert report["temporal_leakage_findings"] == 0
    assert report["clinical_observations_total"] == 3

    # Verify BOTH companion .txt variable manifests exist and list all columns
    src_manifest = Path(report["source_variables_manifest"])
    wh_manifest = Path(report["warehouse_variables_manifest"])
    assert src_manifest.exists()
    assert wh_manifest.exists()

    src_txt = src_manifest.read_text(encoding="utf-8")
    assert "studies.txt" in src_txt
    assert "outcome_analyses.txt" in src_txt
    assert "non_inferiority_type" in src_txt

    wh_txt = wh_manifest.read_text(encoding="utf-8")
    assert "trial_versions.snapshot_json (Unpacked Nested JSON Variables)" in wh_txt
    assert "outcome_measures[].analyses[].p_value_numeric" in wh_txt

    # 2. Cutoff 2020-01-01 retains NCT03667690 (redacts 2023 results) and excludes NCT04368559 (2020-04-30)!
    early_wh_path = tmp_path / "early_aact.sqlite"
    with PharmaWarehouse(early_wh_path) as early_wh:
        early_rep = import_aact_snapshot(
            aact_zip,
            early_wh,
            drug_query="rezafungin",
            prediction_cutoff=date(2020, 1, 1),
        )
        assert early_rep.studies_ingested == 1
        assert early_rep.temporal_leakage_findings == 3  # 2023 results + 2022 completion + 2020-04-30 study excluded
        assert early_rep.clinical_observations_total == 0  # 2023 results redacted at 2020 cutoff!


def test_universal_variables_manifests_across_fetch_export_gold_cli_and_mcp(tmp_path: Path, capsys):
    # 1. Fetch CSV dataset -> automatic variables_schema.txt with CSV column headers and inferred types
    csv_payload = b"species_id,scientific_name,genome_size_mb,is_type_strain\n101,Saccharomyces cerevisiae,12.1,true\n"
    expected_sha = hashlib.sha256(csv_payload).hexdigest()

    def csv_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=csv_payload, request=req)

    with httpx.Client(transport=httpx.MockTransport(csv_handler)) as client:
        fetch_dir, f_manifest = fetch_recipe("fypo-obo", output_dir=tmp_path / "fetched", client=client)
    assert f_manifest.sha256 == expected_sha
    fetch_var_txt = fetch_dir / DEFAULT_MANIFEST_FILENAME
    assert fetch_var_txt.exists()
    assert verify_artifact_dir(fetch_dir).verified is True

    # 2. Run bundle + tabular / Frictionless / RO-Crate exports -> automatic variables_schema.txt
    run_dir = tmp_path / "runs" / "sample-run"
    store = RunStore(run_dir)
    raw = store.save_raw(
        "rxnorm",
        "rxcui",
        "https://rxnav.nlm.nih.gov/REST/rxcui.json",
        b'{"idGroup":{"rxnormId":["1"]}}',
    )
    now = utc_now()
    prov = Provenance(
        source="rxnorm",
        source_homepage="https://www.nlm.nih.gov/research/umls/rxnorm/",
        request_url=raw["request_url"],
        query={"name": "caspofungin"},
        raw_path=raw["path"],
        raw_sha256=raw["sha256"],
        retrieved_at=now,
        connector_version="0.7.0",
        license_note="Public domain NLM RxNorm",
    )
    rec = AssertionRecord(
        record_id="rxnorm:1",
        source="rxnorm",
        source_record_id="1",
        record_type="drug_concept",
        title="caspofungin",
        attributes={"rxcui": "1", "tty": "IN", "brand_names": ["Cancidas"]},
        provenance=prov,
    )
    rf = store.write_records([rec])
    st = [SourceStatus(source="rxnorm", status="success", complete=True, query={}, record_count=1)]
    sf = store.write_statuses(st)
    rm = RunManifest(
        run_id="sample-run",
        tool_version="0.7.0",
        command="lookup caspofungin",
        query={"name": "caspofungin"},
        started_at=now,
        completed_at=now,
        record_count=1,
        statuses=st,
        raw_files=store.raw_files,
        retrieval_events=store.retrieval_events,
        output_files=[rf, sf, DEFAULT_MANIFEST_FILENAME, "manifest.json"],
        limitations=[],
    )
    store.write_manifest(rm)
    write_run_variables_manifest(run_dir, manifest=rm, records=[rec])

    exp_dir = tmp_path / "exported"
    export_tabular(run_dir, output_dir=exp_dir)
    export_frictionless(run_dir, output_dir=exp_dir)
    crate_path = export_rocrate(run_dir, output_dir=exp_dir)
    assert (exp_dir / DEFAULT_MANIFEST_FILENAME).exists()
    crate_json = json.loads(crate_path.read_text(encoding="utf-8"))
    assert any(item.get("@id") == DEFAULT_MANIFEST_FILENAME for item in crate_json["@graph"])

    # Tampering with variables_schema.txt header is caught by fbb verify!
    orig_var = (run_dir / DEFAULT_MANIFEST_FILENAME).read_text(encoding="utf-8")
    (run_dir / DEFAULT_MANIFEST_FILENAME).write_text("corrupted header\n", encoding="utf-8")
    bad_v = verify_artifact_dir(run_dir)
    assert bad_v.verified is False
    assert any("Malformed variables_schema.txt" in e for e in bad_v.errors)
    (run_dir / DEFAULT_MANIFEST_FILENAME).write_text(orig_var, encoding="utf-8")
    assert verify_artifact_dir(run_dir).verified is True

    # 3. Gold export emits gold/variables_schema.txt
    wh_file = tmp_path / "gold_test.sqlite"
    with PharmaWarehouse(wh_file) as wh:
        d_obj, _ = PharmaceuticalEntityResolver().resolve_drug("caspofungin")
        wh.upsert_drug(d_obj)
        gold_map = wh.export_gold_json_or_duckdb(tmp_path / "gold_out")
    assert "variables_manifest" in gold_map
    assert Path(gold_map["variables_manifest"]).exists()
    assert "gold_drugs.jsonl" in Path(gold_map["variables_manifest"]).read_text(encoding="utf-8")

    # 4. Pack variables manifest helper + CLI `fbb variables` multi-target consolidation + MCP tool
    pack_dir = tmp_path / "fungal-pharma-pack"
    pack_dir.mkdir()
    p_txt = write_pack_variables_manifest(pack_dir)
    assert p_txt.exists()

    consolidated_out = tmp_path / "master_migration_variables.txt"
    assert (
        run(
            [
                "variables",
                str(run_dir),
                str(fetch_dir),
                str(wh_file),
                str(tmp_path / "gold_out"),
                "--output",
                str(consolidated_out),
                "--json",
            ]
        )
        == 0
    )
    cli_summary = json.loads(capsys.readouterr().out)
    assert cli_summary["sections_inspected"] == 4
    assert cli_summary["variables_or_columns"] > 50
    master_text = consolidated_out.read_text(encoding="utf-8")
    assert "manifest_kind: consolidated_multi_database_catalog" in master_text
    assert "attributes.brand_names" in master_text

    # MCP export_variables_txt + pharma_import_aact via JSON-RPC handle_request
    mcp_resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 77,
            "method": "tools/call",
            "params": {
                "name": "export_variables_txt",
                "arguments": {
                    "targets": [str(run_dir), str(wh_file)],
                    "output_path": str(tmp_path / "mcp_consolidated.txt"),
                },
            },
        }
    )
    assert mcp_resp is not None and mcp_resp["result"]["isError"] is False
    mcp_payload = json.loads(mcp_resp["result"]["content"][0]["text"])
    assert mcp_payload["sections_inspected"] == 2
    assert (tmp_path / "mcp_consolidated.txt").exists()

    aact_zip = _build_sample_aact_zip(tmp_path / "mcp_aact.zip")
    mcp_aact_resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 78,
            "method": "tools/call",
            "params": {
                "name": "pharma_import_aact",
                "arguments": {
                    "snapshot_path": str(aact_zip),
                    "warehouse_path": str(tmp_path / "mcp_aact_wh.sqlite"),
                    "nct_ids": ["NCT03667690"],
                },
            },
        }
    )
    assert mcp_aact_resp is not None and mcp_aact_resp["result"]["isError"] is False
    aact_mcp_payload = json.loads(mcp_aact_resp["result"]["content"][0]["text"])
    assert aact_mcp_payload["studies_ingested"] == 1
    assert Path(aact_mcp_payload["source_variables_manifest"]).exists()
    assert Path(aact_mcp_payload["warehouse_variables_manifest"]).exists()

    # Also test parent-directory discovery via generate_variables_manifest
    parent_dest, parent_sum = generate_variables_manifest([tmp_path], output_path=tmp_path / "all_discovered.txt")
    assert parent_dest.exists()
    assert parent_sum["sections_inspected"] >= 4
