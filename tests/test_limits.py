import httpx

from fungis_bio_break.connectors.pubchem import PubChemConnector
from fungis_bio_break.connectors.uniprot import UniProtConnector


def test_uniprot_discloses_effective_page_cap(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "uniprot"})

    def handler(request):
        assert request.url.params["size"] == "100"
        return httpx.Response(200, json={"results": []}, request=request)

    ctx = make_context(handler, source)
    result = UniProtConnector().collect_taxon("Pleurotus ostreatus", 300, ctx)
    assert result.records == []
    assert "requested 300" in result.message
    assert "cap 100" in result.message


def test_pubchem_applies_record_limit(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "pubchem"})

    def handler(request):
        payload = {
            "PropertyTable": {
                "Properties": [{"CID": 5284373, "Title": "Cyclosporine"}, {"CID": 5311066, "Title": "Tacrolimus"}]
            }
        }
        return httpx.Response(200, json=payload, request=request)

    ctx = make_context(handler, source)
    result = PubChemConnector().lookup("cyclosporine", 1, ctx)
    assert len(result.records) == 1
    assert result.records[0].source_record_id == "5284373"
    assert "1 of 2" in result.message
