import httpx

from fungis_bio_break.connectors.alphafold import AlphaFoldConnector
from fungis_bio_break.connectors.europe_pmc import EuropePMCConnector
from fungis_bio_break.connectors.ncbi_taxonomy import NCBITaxonomyConnector
from fungis_bio_break.connectors.pubchem import PubChemConnector
from fungis_bio_break.connectors.rcsb_pdb import RCSBPDBConnector
from fungis_bio_break.connectors.uniprot import UniProtConnector


def test_uniprot_normalizes_protein_and_organism(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "uniprot"})

    def handler(request):
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "primaryAccession": "Q12729",
                        "uniProtkbId": "LAC2_PLEOS",
                        "entryType": "UniProtKB reviewed (Swiss-Prot)",
                        "organism": {
                            "scientificName": "Pleurotus ostreatus",
                            "taxonIdentifier": 5322,
                        },
                        "proteinDescription": {"recommendedName": {"fullName": {"value": "Laccase-2"}}},
                        "sequence": {"length": 533},
                    }
                ]
            },
            request=request,
        )

    ctx = make_context(handler, source)
    result = UniProtConnector().collect_taxon("Pleurotus ostreatus", 5, ctx)
    record = result.records[0]
    assert record.record_id == "uniprot:Q12729"
    assert record.title == "Laccase-2"
    assert record.taxa[0].ncbi_taxon_id == 5322


def test_literature_search_does_not_infer_taxon(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "europe-pmc"})

    def handler(request):
        return httpx.Response(
            200,
            json={
                "hitCount": 1,
                "resultList": {
                    "result": [{"source": "MED", "id": "28480267", "title": "A fungal study", "pmid": "28480267"}]
                },
            },
            request=request,
        )

    ctx = make_context(handler, source)
    result = EuropePMCConnector().collect_taxon("Pleurotus ostreatus", 5, ctx)
    assert result.records[0].record_type == "literature"
    assert result.records[0].taxa == []
    assert "does not establish" in result.message


def test_ncbi_taxonomy_two_step_lookup(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "ncbi-taxonomy"})

    def handler(request):
        if request.url.path.endswith("esearch.fcgi"):
            payload = {"esearchresult": {"idlist": ["5322"]}}
        else:
            payload = {
                "result": {
                    "uids": ["5322"],
                    "5322": {"scientificname": "Pleurotus ostreatus", "rank": "species"},
                }
            }
        return httpx.Response(200, json=payload, request=request)

    ctx = make_context(handler, source)
    result = NCBITaxonomyConnector().resolve("Pleurotus ostreatus", 5, ctx)
    assert result.records[0].taxa[0].ncbi_taxon_id == 5322
    assert len(result.request_urls) == 2


def test_pdb_entry_search_preserves_entry_scope(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "rcsb-pdb"})

    def handler(request):
        assert request.method == "POST"
        return httpx.Response(
            200,
            json={"total_count": 1, "result_set": [{"identifier": "6IQY", "score": 1.0}]},
            request=request,
        )

    ctx = make_context(handler, source)
    result = RCSBPDBConnector().collect_taxon("Pleurotus ostreatus", 5, ctx)
    assert result.records[0].source_url == "https://www.rcsb.org/structure/6IQY"
    assert result.records[0].taxa == []


def test_pubchem_lookup_does_not_infer_fungal_origin(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "pubchem"})

    def handler(request):
        return httpx.Response(
            200,
            json={"PropertyTable": {"Properties": [{"CID": 5284373, "Title": "Cyclosporine"}]}},
            request=request,
        )

    ctx = make_context(handler, source)
    result = PubChemConnector().lookup("cyclosporine", 5, ctx)
    assert result.records[0].record_id == "pubchem:5284373"
    assert result.records[0].taxa == []
    assert "no fungal origin" in result.message.lower()


def test_alphafold_lookup_marks_prediction(make_context, source_spec):
    source = source_spec.model_copy(update={"id": "alphafold-db"})

    def handler(request):
        return httpx.Response(
            200,
            json=[
                {
                    "modelEntityId": "AF-Q12729-F1",
                    "uniprotAccession": "Q12729",
                    "organismScientificName": "Pleurotus ostreatus",
                    "taxId": 5322,
                    "globalMetricValue": 88.5,
                    "isUniProtReviewed": True,
                    "latestVersion": 6,
                }
            ],
            request=request,
        )

    ctx = make_context(handler, source)
    result = AlphaFoldConnector().lookup("q12729", 5, ctx)
    assert result.records[0].record_type == "predicted_structure"
    assert result.records[0].attributes["latestVersion"] == 6
    assert result.records[0].record_id == "alphafold-db:AF-Q12729-F1"
    assert result.records[0].taxa[0].ncbi_taxon_id == 5322
    assert "paeImageUrl" not in result.records[0].attributes
