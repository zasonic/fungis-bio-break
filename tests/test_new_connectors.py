"""Offline tests for the 5 newly promoted connectors (GNVerifier, StrainInfo, MediaDive, InterPro, OpenAlex)."""

from __future__ import annotations

import httpx

from fungis_bio_break.connectors.gnverifier import GlobalNamesVerifierConnector
from fungis_bio_break.connectors.interpro import InterProConnector
from fungis_bio_break.connectors.mediadive import MediaDiveConnector
from fungis_bio_break.connectors.openalex import OpenAlexConnector
from fungis_bio_break.connectors.straininfo import StrainInfoConnector


def test_gnverifier_returns_candidates_without_equivalence(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "global-names-verifier"})

    def handler(request):
        assert request.method == "POST"
        return httpx.Response(
            200,
            json={
                "names": [
                    {
                        "name": "Pleurotus ostreatus",
                        "matchType": "Exact",
                        "results": [
                            {
                                "dataSourceId": 1,
                                "dataSourceTitleShort": "Catalogue of Life",
                                "recordId": "4KD33",
                                "matchedName": "Pleurotus ostreatus (Jacq.) P. Kumm.",
                                "matchedCanonicalSimple": "Pleurotus ostreatus",
                                "taxonomicStatus": "Accepted",
                                "matchType": "Exact",
                                "sortScore": 0.98,
                            },
                            {
                                "dataSourceId": 5,
                                "dataSourceTitleShort": "Index Fungorum",
                                "recordId": "174220",
                                "matchedName": "Pleurotus ostreatus",
                                "taxonomicStatus": "Accepted",
                                "matchType": "Exact",
                                "sortScore": 0.97,
                            },
                        ],
                    }
                ]
            },
            request=request,
        )

    ctx = make_context(handler, source)
    result = GlobalNamesVerifierConnector().resolve("Pleurotus ostreatus", 1, ctx)
    assert len(result.records) == 1
    assert result.complete is False
    assert result.records[0].record_id == "global-names-verifier:1:4KD33"
    assert result.records[0].record_type == "taxon_verification"
    assert "never establish taxonomic equivalence" in result.message


def test_straininfo_collect_and_lookup_keep_si_id_and_si_dp_distinct(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "straininfo"})

    def handler(request):
        path = request.url.path
        if "/search/strain/tax_name/" in path:
            return httpx.Response(200, json=[39341, 99999], request=request)
        if "/search/strain/des/" in path:
            return httpx.Response(200, json=[39341], request=request)
        if "/data/strain/max/" in path:
            return httpx.Response(
                200,
                json=[
                    {
                        "strain": {
                            "siID": 39341,
                            "doi": "10.60712/SI-ID39341.1",
                            "bdID": 139392,
                            "status": "published online",
                            "typeStrain": True,
                            "taxon": {"name": "Escherichia coli", "ncbi": 562, "lpsn": 776057},
                            "relation": {
                                "designation": ["NCTC 10537"],
                                "deposit": [
                                    {"siDP": 106369, "designation": "ATCC 29066"},
                                    {"siDP": 158618, "designation": "DSM 3996"},
                                ],
                            },
                        }
                    }
                ],
                request=request,
            )
        return httpx.Response(404, request=request)

    ctx = make_context(handler, source)
    # Collect with missing ID 99999 -> complete must be False
    res = StrainInfoConnector().collect_taxon("Escherichia coli", 5, ctx)
    assert len(res.records) == 1
    assert res.complete is False
    rec = res.records[0]
    assert rec.record_id == "straininfo:SI-ID:39341"
    assert rec.attributes["doi"] == "10.60712/SI-ID39341.1"
    assert rec.attributes["deposit_count"] == 2
    assert rec.taxa[0].ncbi_taxon_id == 562

    # Lookup by designation
    res_lookup = StrainInfoConnector().lookup("ATCC 29066", 5, ctx)
    assert len(res_lookup.records) == 1
    assert res_lookup.complete is True

    # Lookup directly by SI-ID
    res_si = StrainInfoConnector().lookup("SI-ID:39341", 5, ctx)
    assert len(res_si.records) == 1
    assert res_si.complete is True


def test_mediadive_medium_and_strain_lookup(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "mediadive"})

    def handler(request):
        path = request.url.path
        if path.endswith("/rest/medium/1"):
            return httpx.Response(
                200,
                json={
                    "status": 200,
                    "data": {
                        "medium": {
                            "id": "1",
                            "name": "NUTRIENT AGAR",
                            "complex_medium": True,
                            "source": "DSMZ",
                            "min_pH": 7.0,
                            "max_pH": 7.0,
                        },
                        "solutions": [{"id": 10, "name": "Main solution"}],
                    },
                },
                request=request,
            )
        if "/rest/strain/ccno/" in path:
            return httpx.Response(
                200,
                json={
                    "status": 200,
                    "data": [
                        {
                            "id": 42,
                            "ccno": "DSM 1",
                            "species": "Bacillus subtilis",
                            "domain": "B",
                            "bacdive_id": 1152,
                            "media": [{"medium_id": "1", "growth": True}],
                        }
                    ],
                },
                request=request,
            )
        return httpx.Response(200, json={}, request=request)

    ctx = make_context(handler, source)
    med = MediaDiveConnector().lookup("1", 5, ctx)
    assert med.records[0].record_id == "mediadive:medium:1"
    assert med.records[0].taxa == []
    assert med.records[0].attributes["solutions"][0]["id"] == 10

    strain = MediaDiveConnector().lookup("ccno:DSM 1", 5, ctx)
    assert strain.records[0].record_id == "mediadive:strain:42"
    assert strain.records[0].attributes["domain"] == "Bacteria"
    assert strain.records[0].taxa[0].scientific_name == "Bacillus subtilis"


def test_interpro_search_and_accession_lookups(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "interpro"})

    def handler(request):
        path = request.url.path
        if path.endswith("/entry/interpro/"):
            return httpx.Response(
                200,
                json={
                    "count": 1,
                    "results": [
                        {
                            "metadata": {
                                "accession": "IPR000504",
                                "name": "RNA recognition motif domain",
                                "type": "domain",
                                "source_database": "interpro",
                            }
                        }
                    ],
                },
                request=request,
            )
        if path.rstrip("/").endswith("/entry/interpro/IPR000504"):
            return httpx.Response(
                200,
                json={
                    "metadata": {
                        "accession": "IPR000504",
                        "name": {"name": "RNA recognition motif domain"},
                        "type": "domain",
                        "source_database": "interpro",
                    }
                },
                request=request,
            )
        if "/entry/interpro/protein/uniprot/P00549" in path:
            return httpx.Response(
                200,
                json={
                    "count": 1,
                    "results": [
                        {
                            "metadata": {
                                "accession": "IPR001697",
                                "name": "Pyruvate kinase",
                                "type": "family",
                                "source_database": "interpro",
                            }
                        }
                    ],
                },
                request=request,
            )
        return httpx.Response(404, request=request)

    ctx = make_context(handler, source)
    search_res = InterProConnector().collect_taxon("RNA", 5, ctx)
    assert search_res.records[0].record_id == "interpro:IPR000504"
    assert search_res.records[0].taxa == []

    ipr_res = InterProConnector().lookup("IPR000504", 5, ctx)
    assert ipr_res.records[0].title == "RNA recognition motif domain"

    prot_res = InterProConnector().lookup("P00549", 5, ctx)
    assert prot_res.records[0].record_id == "interpro:IPR001697"


def test_openalex_literature_does_not_infer_taxon_and_redacts_credentials(make_context, source_spec, monkeypatch):
    monkeypatch.setenv("OPENALEX_EMAIL", "researcher@nih.gov")
    monkeypatch.setenv("OPENALEX_API_KEY", "super-secret-key")
    source = source_spec.model_copy(update={"id": "openalex"})

    def handler(request):
        if request.url.path.endswith("/works"):
            return httpx.Response(
                200,
                json={
                    "meta": {"count": 1},
                    "results": [
                        {
                            "id": "https://openalex.org/W123456",
                            "doi": "https://doi.org/10.1126/science.1256688",
                            "display_name": "Fungal diversity in soils",
                            "publication_year": 2025,
                            "type": "article",
                            "cited_by_count": 12,
                            "authorships": [{"author": {"display_name": "A. Mycologist"}}],
                        }
                    ],
                },
                request=request,
            )
        return httpx.Response(
            200,
            json={
                "id": "https://openalex.org/W123456",
                "doi": "https://doi.org/10.1126/science.1256688",
                "display_name": "Fungal diversity in soils",
            },
            request=request,
        )

    ctx = make_context(handler, source)
    res = OpenAlexConnector().collect_taxon("Pleurotus ostreatus", 5, ctx)
    rec = res.records[0]
    assert rec.record_id == "openalex:W123456"
    assert rec.record_type == "literature"
    assert rec.taxa == []
    assert "does not establish a biological association" in res.message
    assert "researcher@nih.gov" not in rec.provenance.request_url
    assert "super-secret-key" not in rec.provenance.request_url
    assert rec.provenance.query["mailto"] == "REDACTED"
    assert rec.provenance.query["api_key"] == "REDACTED"

    lookup_res = OpenAlexConnector().lookup("10.1126/science.1256688", 5, ctx)
    assert lookup_res.records[0].record_id == "openalex:W123456"
