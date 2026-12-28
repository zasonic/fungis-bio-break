import json

import httpx

from fungis_bio_break.connectors.base import sanitize_query, sanitize_url


def test_credentials_are_redacted_from_urls_and_queries():
    url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?api_key=secret&email=researcher@nih.gov&db=taxonomy"
    sanitized = sanitize_url(url)
    assert "secret" not in sanitized
    assert "researcher@nih.gov" not in sanitized
    assert "db=taxonomy" in sanitized
    assert sanitize_query({"api_key": "secret", "nested": [{"token": "abc"}]}) == {
        "api_key": "REDACTED",
        "nested": [{"token": "REDACTED"}],
    }


def test_capture_does_not_persist_credentials(make_context):
    ctx = make_context(lambda request: httpx.Response(200))
    request = httpx.Request("GET", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?api_key=super-secret")
    response = httpx.Response(200, json={"value": 1}, request=request)
    _, provenance = ctx.capture_json(
        response,
        label="test",
        query={"api_key": "super-secret", "safe": "yes"},
    )
    persisted = json.dumps(
        {
            "provenance": provenance.model_dump(mode="json"),
            "events": ctx.store.retrieval_events,
        }
    )
    assert "super-secret" not in persisted
    assert "REDACTED" in persisted


def test_204_is_an_empty_json_result_not_a_parse_error(make_context):
    ctx = make_context(lambda request: httpx.Response(204))
    request = httpx.Request("GET", "https://api.gbif.org/v1/species/match")
    response = httpx.Response(204, request=request)
    payload, _ = ctx.capture_json(response, label="empty", query={})
    assert payload == {}
    assert ctx.store.raw_files[0]["bytes"] == 0


def test_remote_protocol_error_is_retried_and_recovers(make_context, monkeypatch):
    from fungis_bio_break.connectors.base import BaseConnector

    class TestRetryConnector(BaseConnector):
        source_id = "gbif"

    monkeypatch.setattr("fungis_bio_break.connectors.base.time.sleep", lambda _: None)
    attempts = 0

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.", request=request)
        return httpx.Response(200, json={"recovered": True}, request=request)

    ctx = make_context(flaky_handler)
    payload, prov = TestRetryConnector()._request_json(
        ctx,
        "GET",
        "https://api.gbif.org/v1/species/match",
        label="retry-test",
        query={"q": "Candida"},
    )
    assert attempts == 2
    assert payload == {"recovered": True}
    assert prov.raw_sha256 is not None

