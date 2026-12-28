"""HTTP, credential-safe raw capture, and connector contracts."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from fungis_bio_break import __version__
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance, SourceSpec
from fungis_bio_break.storage import RunStore

SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "access_token",
    "token",
    "authorization",
    "cookie",
    "email",
    "mailto",
}


def sanitize_query(value: Any) -> Any:
    """Recursively redact common credential/contact fields before persistence."""

    if isinstance(value, dict):
        return {
            key: "REDACTED" if key.lower() in SENSITIVE_KEYS else sanitize_query(item) for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize_query(item) for item in value]
    return value


def sanitize_url(url: str) -> str:
    """Remove credentials and contact details from query strings in run metadata."""

    parts = urlsplit(url)
    parameters = [
        (key, "REDACTED" if key.lower() in SENSITIVE_KEYS else value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(parameters), parts.fragment))


@dataclass
class CollectionContext:
    client: httpx.Client
    store: RunStore
    source: SourceSpec
    options: dict[str, Any] = field(default_factory=dict)

    def capture_json(
        self,
        response: httpx.Response,
        *,
        label: str,
        query: dict[str, Any],
    ) -> tuple[Any, Provenance]:
        request_url = sanitize_url(str(response.request.url))
        event_metadata = {
            "retrieved_at": datetime.now(UTC).isoformat(),
            "http_status": response.status_code,
            "media_type": response.headers.get("Content-Type"),
            "etag": response.headers.get("ETag"),
            "last_modified": response.headers.get("Last-Modified"),
            "stored_bytes": "httpx response.content after HTTP content decoding",
        }
        raw = self.store.save_raw(
            self.source.id,
            label,
            request_url,
            response.content,
            event_metadata=event_metadata,
        )
        if response.status_code == 204 or not response.content:
            payload: Any = {}
        else:
            try:
                payload = response.json()
            except ValueError as exc:
                raise ConnectorError(
                    "invalid_response",
                    f"{self.source.id} returned a non-JSON response; raw bytes were retained",
                    request_urls=[request_url],
                ) from exc
        provenance = Provenance(
            source=self.source.id,
            source_homepage=self.source.homepage,
            request_url=request_url,
            query=sanitize_query(query),
            raw_path=raw["path"],
            raw_sha256=raw["sha256"],
            connector_version=__version__,
            license_note=self.source.license,
        )
        return payload, provenance

    def capture_text(
        self,
        response: httpx.Response,
        *,
        label: str,
        query: dict[str, Any],
        extension: str = "xml",
    ) -> tuple[str, Provenance]:
        request_url = sanitize_url(str(response.request.url))
        event_metadata = {
            "retrieved_at": datetime.now(UTC).isoformat(),
            "http_status": response.status_code,
            "media_type": response.headers.get("Content-Type"),
            "etag": response.headers.get("ETag"),
            "last_modified": response.headers.get("Last-Modified"),
            "stored_bytes": "httpx response.content after HTTP content decoding",
        }
        raw = self.store.save_raw(
            self.source.id,
            label,
            request_url,
            response.content,
            event_metadata=event_metadata,
            extension=extension,
        )
        text_body = "" if (response.status_code == 204 or not response.content) else response.text
        provenance = Provenance(
            source=self.source.id,
            source_homepage=self.source.homepage,
            request_url=request_url,
            query=sanitize_query(query),
            raw_path=raw["path"],
            raw_sha256=raw["sha256"],
            connector_version=__version__,
            license_note=self.source.license,
        )
        return text_body, provenance


@dataclass
class ConnectorResult:
    records: list[AssertionRecord] = field(default_factory=list)
    request_urls: list[str] = field(default_factory=list)
    message: str | None = None
    complete: bool = True


class BaseConnector:
    source_id: ClassVar[str]
    max_retries: ClassVar[int] = 3

    def _request_json(
        self,
        ctx: CollectionContext,
        method: str,
        url: str,
        *,
        label: str,
        query: dict[str, Any],
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> tuple[Any, Provenance]:
        request_urls: list[str] = []
        last_message = "request failed"
        for attempt in range(self.max_retries):
            try:
                response = ctx.client.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers={"Accept": "application/json"},
                )
                request_url = sanitize_url(str(response.request.url))
                request_urls.append(request_url)
                if response.status_code in {429, 500, 502, 503, 504}:
                    last_message = f"HTTP {response.status_code} from {self.source_id}"
                    if attempt + 1 < self.max_retries:
                        retry_after = response.headers.get("Retry-After")
                        delay = min(float(retry_after), 10.0) if retry_after else 0.5 * (2**attempt)
                        time.sleep(delay)
                        continue
                response.raise_for_status()
                return ctx.capture_json(response, label=label, query=query)
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                raise ConnectorError(
                    "http_error",
                    f"{self.source_id} returned HTTP {status}; no biological absence is implied",
                    request_urls=request_urls,
                ) from exc
            except httpx.TransportError as exc:
                # Covers TimeoutException, NetworkError, and ProtocolError (e.g. RemoteProtocolError).
                # Do not persist exception strings: they may contain credentialed request URLs.
                last_message = f"{self.source_id} {type(exc).__name__}"
                if attempt + 1 < self.max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
            except ValueError as exc:
                raise ConnectorError(
                    "request_failed", f"{self.source_id} received invalid request parameters: {exc}"
                ) from exc
        raise ConnectorError(
            "request_failed",
            f"{last_message}; no biological absence is implied",
            request_urls=request_urls,
        )

    def _request_text(
        self,
        ctx: CollectionContext,
        method: str,
        url: str,
        *,
        label: str,
        query: dict[str, Any],
        params: dict[str, Any] | None = None,
        accept: str = "application/xml, text/xml;q=0.9, */*;q=0.8",
        extension: str = "xml",
    ) -> tuple[str, Provenance]:
        request_urls: list[str] = []
        last_message = "request failed"
        for attempt in range(self.max_retries):
            try:
                response = ctx.client.request(
                    method,
                    url,
                    params=params,
                    headers={"Accept": accept},
                )
                request_url = sanitize_url(str(response.request.url))
                request_urls.append(request_url)
                if response.status_code in {429, 500, 502, 503, 504}:
                    last_message = f"HTTP {response.status_code} from {self.source_id}"
                    if attempt + 1 < self.max_retries:
                        retry_after = response.headers.get("Retry-After")
                        delay = min(float(retry_after), 10.0) if retry_after else 0.5 * (2**attempt)
                        time.sleep(delay)
                        continue
                response.raise_for_status()
                return ctx.capture_text(response, label=label, query=query, extension=extension)
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                raise ConnectorError(
                    "http_error",
                    f"{self.source_id} returned HTTP {status}; no biological absence is implied",
                    request_urls=request_urls,
                ) from exc
            except httpx.TransportError as exc:
                last_message = f"{self.source_id} {type(exc).__name__}"
                if attempt + 1 < self.max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
            except ValueError as exc:
                raise ConnectorError(
                    "request_failed", f"{self.source_id} received invalid request parameters: {exc}"
                ) from exc
        raise ConnectorError(
            "request_failed",
            f"{last_message}; no biological absence is implied",
            request_urls=request_urls,
        )

    def resolve(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raise ConnectorError("not_supported", f"{self.source_id} does not support name resolution")

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raise ConnectorError("not_supported", f"{self.source_id} does not support taxon collection")

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raise ConnectorError("not_supported", f"{self.source_id} does not support identifier lookup")
