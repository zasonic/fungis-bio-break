import json

import httpx

from fungis_bio_break.connectors.gbif import DEFAULT_CHECKLIST_KEY, GBIFConnector


def test_gbif_v2_resolution_and_independent_occurrence_collection(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "gbif", "name": "GBIF"})

    def handler(request):
        if request.url.path == "/v2/species/match":
            assert request.url.params["checklistKey"] == DEFAULT_CHECKLIST_KEY
            payload = {
                "usage": {
                    "key": "4KF6G",
                    "name": "Pleurotus ostreatus (Jacq.) P. Kumm.",
                    "canonicalName": "Pleurotus ostreatus",
                    "rank": "SPECIES",
                    "status": "ACCEPTED",
                },
                "classification": [{"key": "F", "name": "Fungi", "rank": "KINGDOM"}],
                "diagnostics": {"matchType": "EXACT", "confidence": 99},
            }
        elif request.url.path == "/v1/occurrence/search":
            assert request.url.params["scientific_name"] == "Pleurotus ostreatus"
            assert request.url.params["kingdom"] == "Fungi"
            payload = {
                "count": 1,
                "results": [
                    {
                        "key": 42,
                        "scientificName": "Pleurotus ostreatus",
                        "taxonKey": 2526530,
                        "countryCode": "US",
                        "basisOfRecord": "HUMAN_OBSERVATION",
                        "license": "https://creativecommons.org/licenses/by/4.0/",
                        "media": [{"identifier": "https://www.gbif.org/occurrence/42", "license": "CC0"}],
                    }
                ],
            }
        else:
            raise AssertionError(request.url)
        return httpx.Response(200, json=payload, request=request)

    ctx = make_context(handler, source)
    connector = GBIFConnector()
    resolved = connector.resolve("Pleurotus ostreatus", 10, ctx)
    assert resolved.records[0].taxa[0].gbif_usage_key == "4KF6G"
    assert resolved.records[0].taxa[0].gbif_checklist_key == DEFAULT_CHECKLIST_KEY
    assert resolved.records[0].source_url is None

    collected = connector.collect_taxon("Pleurotus ostreatus", 10, ctx)
    assert collected.records[0].record_id == "gbif:42"
    assert collected.records[0].attributes["countryCode"] == "US"
    assert collected.records[0].attributes["media"][0]["license"] == "CC0"
    assert collected.records[0].taxa[0].gbif_usage_key == "2526530"
    assert len(ctx.store.raw_files) == 2
    assert len(ctx.store.retrieval_events) == 2
    for raw in ctx.store.raw_files:
        content = (ctx.store.run_dir / raw["path"]).read_text()
        assert json.loads(content)


def test_gbif_explicit_bacterial_scope_for_match_and_occurrences(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "gbif", "name": "GBIF"})

    def handler(request):
        if request.url.path == "/v2/species/match":
            payload = {
                "usage": {"key": "b1", "name": "Escherichia coli", "rank": "SPECIES", "status": "ACCEPTED"},
                "classification": [
                    {"key": "B", "name": "Bacteria", "rank": "DOMAIN"},
                    {"key": "P", "name": "Pseudomonadati", "rank": "KINGDOM"},
                ],
                "diagnostics": {"matchType": "EXACT", "confidence": 100},
            }
        elif request.url.path == "/v1/occurrence/search":
            assert request.url.params["kingdom"] == "Bacteria"
            payload = {
                "count": 1,
                "results": [
                    {
                        "key": 99,
                        "scientificName": "Escherichia coli",
                        "taxonKey": 570,
                        "kingdom": "Bacteria",
                    }
                ],
            }
        else:
            raise AssertionError(request.url)
        return httpx.Response(200, json=payload, request=request)

    ctx = make_context(handler, source, options={"gbif_kingdom": "Bacteria"})
    connector = GBIFConnector()
    resolved = connector.resolve("Escherichia coli", 1, ctx)
    collected = connector.collect_taxon("Escherichia coli", 1, ctx)

    assert resolved.records[0].attributes["requestedKingdom"] == "Bacteria"
    assert collected.records[0].attributes["requestedKingdom"] == "Bacteria"
    assert collected.records[0].attributes["kingdom"] == "Bacteria"


def test_gbif_archaea_domain_match(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "gbif", "name": "GBIF"})

    def handler(request):
        payload = {
            "usage": {"key": "a1", "name": "Methanococcus jannaschii", "rank": "SPECIES"},
            "classification": [
                {"key": "A", "name": "Archaea", "rank": "DOMAIN"},
                {"key": "E", "name": "Euryarchaeota", "rank": "PHYLUM"},
            ],
            "diagnostics": {"matchType": "EXACT", "confidence": 100},
        }
        return httpx.Response(200, json=payload, request=request)

    ctx = make_context(handler, source, options={"gbif_kingdom": "Archaea"})
    result = GBIFConnector().resolve("Methanococcus jannaschii", 1, ctx)
    assert len(result.records) == 1
    assert result.records[0].attributes["requestedKingdom"] == "Archaea"
