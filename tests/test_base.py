import json

import httpx

from fungis_bio_break.connectors.base import sanitize_query, sanitize_url


def test_credentials_are_redacted_from_urls_and_queries():
    url = "https://example.org/api?api_key=secret&email=person@example.org&db=taxonomy"
    sanitized = sanitize_url(url)
    assert "secret" not in sanitized
    assert "person@example.org" not in sanitized
    assert "db=taxonomy" in sanitized
    assert sanitize_query({"api_key": "secret", "nested": [{"token": "abc"}]}) == {
        "api_key": "REDACTED",
        "nested": [{"token": "REDACTED"}],
    }


def test_capture_does_not_persist_credentials(make_context):
    ctx = make_context(lambda request: httpx.Response(200))
    request = httpx.Request("GET", "https://example.org/api?api_key=super-secret")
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
    request = httpx.Request("GET", "https://example.org/api")
    response = httpx.Response(204, request=request)
    payload, _ = ctx.capture_json(response, label="empty", query={})
    assert payload == {}
    assert ctx.store.raw_files[0]["bytes"] == 0
