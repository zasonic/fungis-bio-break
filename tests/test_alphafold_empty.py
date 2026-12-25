import httpx
import pytest

from fungis_bio_break.connectors.alphafold import AlphaFoldConnector
from fungis_bio_break.errors import ConnectorError


def _run_with_response(make_context, source_spec, response):
    source = source_spec.model_copy(update={"id": "alphafold-db"})
    ctx = make_context(lambda request: response, source)
    # MockTransport attaches the actual request when response.request is not set.
    return AlphaFoldConnector(), ctx


def test_alphafold_204_returns_empty_not_fabricated_model(make_context, source_spec):
    connector, ctx = _run_with_response(make_context, source_spec, httpx.Response(204))
    result = connector.lookup("A0A000TEST", 5, ctx)
    assert result.records == []
    assert "no model" in result.message


def test_alphafold_empty_object_returns_empty(make_context, source_spec):
    connector, ctx = _run_with_response(make_context, source_spec, httpx.Response(200, json={}))
    result = connector.lookup("A0A000TEST", 5, ctx)
    assert result.records == []


def test_alphafold_missing_model_id_fails_closed(make_context, source_spec):
    connector, ctx = _run_with_response(
        make_context,
        source_spec,
        httpx.Response(200, json=[{"uniprotAccession": "A0A000TEST"}]),
    )
    with pytest.raises(ConnectorError, match="modelEntityId"):
        connector.lookup("A0A000TEST", 5, ctx)
