from __future__ import annotations

import httpx
import pytest

from fungis_bio_break.connectors.bacdive import BacDiveConnector, _taxon_path
from fungis_bio_break.errors import ConnectorError


def strain_record(bacdive_id: int, *, species: str = "Escherichia coli", domain: str = "Bacteria") -> dict:
    return {
        "General": {
            "BacDive-ID": bacdive_id,
            "NCBI tax id": [
                {"NCBI tax id": 999999, "Matching level": "strain"},
                {"NCBI tax id": 562, "Matching level": "species"},
            ],
            "doi": f"10.13145/bacdive{bacdive_id}.20261215.12",
        },
        "Name and taxonomic classification": {
            "domain": domain,
            "phylum": "Pseudomonadota",
            "species": species,
            "strain designation": "B3",
            "type strain": "no",
        },
        "Morphology": {},
        "Sequence information": {
            "16S sequences": {"accession": "LT161881", "database": "nuccore"},
            "genome sequences": [
                {
                    "INSDC accession": "GCA_000005845.2",
                    "IMG accession": "img-123",
                    "BV-BRC accession": "fig|562.1",
                }
            ],
        },
        "Literature": {"culture collection no.": "DSM 308, ATCC 11303"},
        "Reference": [{"@ref": 37, "doi": "10.1093/nar/gkab1119"}],
    }


def test_bacdive_exact_lookup_preserves_nested_record_and_native_fields(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "bacdive", "name": "BacDive"})

    def handler(request):
        if request.url.path == "/v2/taxon/Escherichia/coli":
            payload = {"count": 1, "next": None, "previous": None, "results": [4409]}
        elif request.url.path == "/v2/fetch/4409":
            payload = {"count": 1, "next": None, "previous": None, "results": {"4409": strain_record(4409)}}
        else:
            raise AssertionError(request.url)
        return httpx.Response(200, json=payload, request=request)

    ctx = make_context(handler, source)
    result = BacDiveConnector().collect_taxon("Escherichia coli", 1, ctx)

    assert result.complete is True
    assert len(result.records) == 1
    record = result.records[0]
    assert record.record_id == "bacdive:4409"
    assert record.record_type == "microbial_strain"
    assert record.title == "Escherichia coli B3"
    assert record.taxa[0].scientific_name == "Escherichia coli"
    assert record.taxa[0].ncbi_taxon_id == 562
    assert record.attributes["domain"] == "Bacteria"
    assert record.attributes["culture_collection_numbers"] == ["DSM 308, ATCC 11303"]
    assert record.attributes["sequence_accessions"] == [
        "LT161881",
        "GCA_000005845.2",
        "img-123",
        "fig|562.1",
    ]
    assert record.attributes["record"]["Literature"]["culture collection no."] == "DSM 308, ATCC 11303"
    assert record.attributes["references"] == [{"@ref": 37, "doi": "10.1093/nar/gkab1119"}]
    assert record.attributes["lookup"]["bounded_operation_complete"] is True
    assert record.attributes["lookup"]["lookup_exhausted"] is True
    assert len(ctx.store.retrieval_events) == 2


def test_bacdive_paginates_ids_and_batches_full_record_fetches(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "bacdive"})
    lookup_calls = []
    fetch_calls = []

    def handler(request):
        if request.url.path == "/v2/taxon/Escherichia/coli":
            lookup_calls.append(request.url.params.get("page"))
            if request.url.params.get("page") == "1":
                payload = {"count": 101, "next": None, "results": [101]}
            else:
                payload = {
                    "count": 101,
                    "next": "https://api.bacdive.dsmz.de/v2/taxon/Escherichia/coli?page=1",
                    "results": list(range(1, 101)),
                }
        elif request.url.path.startswith("/v2/fetch/"):
            ids = [int(value) for value in request.url.path.rsplit("/", 1)[1].split(";")]
            fetch_calls.append(ids)
            payload = {
                "count": len(ids),
                "next": None,
                "results": {str(item): {"General": {"BacDive-ID": item}} for item in ids},
            }
        else:
            raise AssertionError(request.url)
        return httpx.Response(200, json=payload, request=request)

    ctx = make_context(handler, source)
    result = BacDiveConnector().collect_taxon("Escherichia coli", 101, ctx)

    assert result.complete is True
    assert len(result.records) == 101
    assert lookup_calls == [None, "1"]
    assert [len(call) for call in fetch_calls] == [100, 1]
    assert result.records[0].record_id == "bacdive:1"
    assert result.records[-1].record_id == "bacdive:101"
    assert result.records[0].attributes["lookup"]["lookup_exhausted"] is True
    assert len(ctx.store.retrieval_events) == 4


def test_bacdive_empty_lookup_is_not_biological_absence(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "bacdive"})

    def handler(request):
        return httpx.Response(200, json={"count": 0, "next": None, "results": []}, request=request)

    result = BacDiveConnector().collect_taxon("Escherichia absentii", 10, make_context(handler, source))
    assert result.records == []
    assert result.complete is True
    assert "never establishes biological absence" in result.message


def test_bacdive_incomplete_lookup_is_explicit(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "bacdive"})

    def handler(request):
        if request.url.path.startswith("/v2/taxon/"):
            payload = {"count": 3, "next": None, "results": [1]}
        else:
            payload = {"count": 1, "next": None, "results": {"1": strain_record(1)}}
        return httpx.Response(200, json=payload, request=request)

    result = BacDiveConnector().collect_taxon("Escherichia coli", 3, make_context(handler, source))
    assert len(result.records) == 1
    assert result.complete is False
    assert result.records[0].attributes["lookup"]["bounded_operation_complete"] is False
    assert "bounded_operation_complete=false" in result.message


def test_bacdive_missing_fetch_ids_remain_visible(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "bacdive"})

    def handler(request):
        if request.url.path.startswith("/v2/taxon/"):
            payload = {"count": 3, "next": None, "results": [1, 2, 3]}
        else:
            payload = {
                "count": 2,
                "next": None,
                "results": {"1": strain_record(1), "2": strain_record(2)},
            }
        return httpx.Response(200, json=payload, request=request)

    result = BacDiveConnector().collect_taxon("Escherichia coli", 3, make_context(handler, source))
    assert len(result.records) == 2
    assert result.complete is False
    assert result.records[0].attributes["lookup"]["missing_fetch_ids"] == [3]
    assert "fetch did not return requested IDs [3]" in result.message


def test_bacdive_archaea_domain_is_not_relabelled_as_bacteria(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "bacdive"})

    def handler(request):
        if request.url.path.startswith("/v2/taxon/"):
            payload = {"count": 1, "next": None, "results": [9]}
        else:
            payload = {
                "count": 1,
                "next": None,
                "results": {"9": strain_record(9, species="Methanococcus jannaschii", domain="Archaea")},
            }
        return httpx.Response(200, json=payload, request=request)

    result = BacDiveConnector().collect_taxon("Methanococcus jannaschii", 1, make_context(handler, source))
    assert result.records[0].attributes["domain"] == "Archaea"
    assert result.records[0].taxa[0].scientific_name == "Methanococcus jannaschii"


@pytest.mark.parametrize(
    "payload",
    [
        {"count": 1, "next": None, "results": {}},
        {"count": "1", "next": None, "results": [1]},
        {"count": 1, "next": None, "results": ["4409"]},
    ],
)
def test_bacdive_malformed_lookup_fails_closed(make_context, source_spec, payload):
    source = source_spec.model_copy(update={"id": "bacdive"})

    def handler(request):
        return httpx.Response(200, json=payload, request=request)

    with pytest.raises(ConnectorError, match="no record was fabricated") as caught:
        BacDiveConnector().collect_taxon("Escherichia coli", 1, make_context(handler, source))
    assert caught.value.code == "invalid_response"


def test_bacdive_taxon_path_supports_subspecies_and_rejects_ambiguity():
    assert _taxon_path("Bacillus subtilis subsp. subtilis") == "Bacillus/subtilis/subtilis"
    assert _taxon_path("Escherichia") == "Escherichia"
    with pytest.raises(ConnectorError) as caught:
        _taxon_path("too many unrestricted name tokens")
    assert caught.value.code == "invalid_request"


def test_runner_preserves_incomplete_connector_state(monkeypatch, tmp_path):
    from fungis_bio_break.connectors.base import ConnectorResult
    from fungis_bio_break.runner import execute

    class IncompleteConnector:
        def collect_taxon(self, name, limit, ctx):
            return ConnectorResult(complete=False, message="one reported ID could not be fetched")

    monkeypatch.setattr("fungis_bio_break.runner.connector_for", lambda source_id: IncompleteConnector())
    run_dir, manifest = execute(
        "collect_taxon",
        ["bacdive"],
        "Escherichia coli",
        limit=1,
        output_root=tmp_path,
    )

    assert manifest.statuses[0].status == "empty"
    assert manifest.statuses[0].complete is False
    assert manifest.statuses[0].message == "one reported ID could not be fetched"
    assert (run_dir / "manifest.json").exists()


@pytest.mark.parametrize(
    ("count", "ids"),
    [(0, [1]), (1, [1, 2])],
)
def test_bacdive_id_count_over_return_is_incomplete(make_context, source_spec, count, ids):
    source = source_spec.model_copy(update={"id": "bacdive"})

    def handler(request):
        if request.url.path.startswith("/v2/taxon/"):
            payload = {"count": count, "next": None, "results": ids}
        else:
            payload = {
                "count": len(ids),
                "next": None,
                "results": {str(item): strain_record(item) for item in ids},
            }
        return httpx.Response(200, json=payload, request=request)

    result = BacDiveConnector().collect_taxon("Escherichia coli", 10, make_context(handler, source))
    assert result.complete is False
    assert result.records[0].attributes["lookup"]["count_over_return"] is True
    assert "exceeds reported match count" in result.message


def test_bacdive_ambiguous_species_taxon_ids_are_not_singularized():
    from fungis_bio_break.connectors.bacdive import _species_ncbi_taxon_id

    general = {
        "NCBI tax id": [
            {"NCBI tax id": 1, "Matching level": "species"},
            {"NCBI tax id": 2, "Matching level": "species"},
        ]
    }
    assert _species_ncbi_taxon_id(general) is None
