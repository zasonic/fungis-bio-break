"""Offline tests for Wave 3 explicit SSSOM taxonomy crosswalks and conflict detection."""

from __future__ import annotations

from pathlib import Path

from fungis_bio_break.cli import run
from fungis_bio_break.crosswalk import build_crosswalk, validate_sssom_tsv
from fungis_bio_break.models import AssertionRecord, Provenance, RunManifest, SourceStatus, TaxonAssertion, utc_now
from fungis_bio_break.storage import RunStore


def _make_run_with_records(tmp_path: Path, records: list[AssertionRecord]) -> Path:
    store = RunStore(tmp_path / "run-test")
    store.write_records(records)
    now = utc_now()
    statuses = [
        SourceStatus(source=src, status="success", complete=True, query={}, record_count=1)
        for src in sorted({r.source for r in records})
    ]
    store.write_statuses(statuses)
    manifest = RunManifest(
        run_id="run-test",
        tool_version="0.3.0",
        command="resolve Pleurotus ostreatus",
        query={"identifier": "Pleurotus ostreatus"},
        started_at=now,
        completed_at=now,
        record_count=len(records),
        statuses=statuses,
        raw_files=[],
        retrieval_events=[],
        output_files=["records.jsonl", "statuses.json", "manifest.json"],
        limitations=[],
    )
    store.write_manifest(manifest)
    return store.run_dir


def _prov(source: str) -> Provenance:
    return Provenance(
        source=source,
        source_homepage="https://www.gbif.org/" if source == "gbif" else "https://www.ncbi.nlm.nih.gov/taxonomy/",
        request_url=(
            "https://api.gbif.org/v1/species/match"
            if source == "gbif"
            else "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
        ),
        query={},
        raw_path=f"raw/{source}/abc.json",
        raw_sha256="a" * 64,
        connector_version="0.3.0",
        license_note="CC BY 4.0",
    )


def test_crosswalk_detects_synonym_rank_homonym_and_never_emits_exact_match(tmp_path):
    records = [
        AssertionRecord(
            record_id="gbif:taxon:1",
            source="gbif",
            source_record_id="1",
            record_type="taxon",
            taxa=[
                TaxonAssertion(
                    scientific_name="Candida auris",
                    source="gbif",
                    gbif_usage_key="1",
                    rank="species",
                    status="SYNONYM",
                )
            ],
            provenance=_prov("gbif"),
        ),
        AssertionRecord(
            record_id="gbif:taxon:2",
            source="gbif",
            source_record_id="2",
            record_type="taxon",
            taxa=[
                TaxonAssertion(
                    scientific_name="Candida auris",
                    source="gbif",
                    gbif_usage_key="2",
                    rank="genus",
                    status="ACCEPTED",
                )
            ],
            provenance=_prov("gbif"),
        ),
        AssertionRecord(
            record_id="ncbi-taxonomy:498019",
            source="ncbi-taxonomy",
            source_record_id="498019",
            record_type="taxon",
            taxa=[
                TaxonAssertion(
                    scientific_name="Candida auris",
                    source="ncbi-taxonomy",
                    ncbi_taxon_id=498019,
                    rank="species",
                    status="accepted",
                )
            ],
            provenance=_prov("ncbi-taxonomy"),
        ),
    ]
    run_dir = _make_run_with_records(tmp_path, records)
    sssom_path, conflicts_path, report = build_crosswalk(run_dir)
    assert sssom_path.exists()
    assert conflicts_path.exists()
    # Hard exit gate: no automated match is ever promoted to skos:exactMatch
    assert all(m.predicate_id != "skos:exactMatch" for m in report.mappings)
    conflict_types = {c.conflict_type for c in report.conflicts}
    assert "rank_mismatch" in conflict_types
    assert "status_conflict" in conflict_types
    assert "one_to_many_or_homonym" in conflict_types

    ok, errors, parsed = validate_sssom_tsv(sssom_path)
    assert ok, errors
    assert len(parsed) == report.mapping_count


def test_sssom_validator_rejects_unreviewed_lexical_exact_match(tmp_path):
    bad_tsv = tmp_path / "bad.sssom.tsv"
    bad_tsv.write_text(
        "# mapping_set_id: https://github.com/zasonic/fungis-bio-break/crosswalk/test\n"
        "# mapping_set_version: v1\n"
        "# curie_map:\n"
        "#   gbif: https://www.gbif.org/species/\n"
        "subject_id\tsubject_label\tpredicate_id\tobject_id\tobject_label\t"
        "mapping_justification\tconfidence\tsubject_source\tobject_source\treview_status\tcomment\n"
        "gbif:9114207\tCandida auris\tskos:exactMatch\tncbitaxon:498019\tCandida auris\t"
        "semapv:LexicalMatching\t1.0\tgbif\tncbi-taxonomy\tunreviewed_candidate\tauto\n",
        encoding="utf-8",
    )
    ok, errors, _ = validate_sssom_tsv(bad_tsv)
    assert ok is False
    assert any("skos:exactMatch" in err for err in errors)
    assert run(["crosswalk", "validate", str(bad_tsv)]) == 1
