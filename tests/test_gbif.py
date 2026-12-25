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
                        "media": [{"identifier": "https://example.org/image.jpg", "license": "CC0"}],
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
