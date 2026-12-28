"""Bounded, auditable connector execution."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx

from fungis_bio_break import __version__
from fungis_bio_break.connectors.base import CollectionContext
from fungis_bio_break.connectors.factory import connector_for
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, RunManifest, SourceStatus, utc_now
from fungis_bio_break.registry import get_source
from fungis_bio_break.storage import RunStore

Operation = Literal["resolve", "collect_taxon", "lookup"]


def new_run_id() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def execute(
    operation: Operation,
    sources: list[str],
    identifier: str,
    *,
    limit: int,
    output_root: Path,
    options: dict[str, Any] | None = None,
) -> tuple[Path, RunManifest]:
    if not 1 <= limit <= 300:
        raise ValueError("limit must be between 1 and 300")
    run_id = new_run_id()
    store = RunStore(output_root / run_id)
    started_at = utc_now()
    records: list[AssertionRecord] = []
    statuses: list[SourceStatus] = []
    options = options or {}
    query = {"operation": operation, "identifier": identifier, "limit": limit, "sources": sources, "options": options}

    with httpx.Client(
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True,
        headers={
            "User-Agent": (
                f"FungisBioBreak/{__version__} (+https://github.com/zasonic/fungis-bio-break; research data aggregator)"
            )
        },
    ) as client:
        commercial_only = bool(options.get("commercial_safe"))
        for source_id in sources:
            spec = get_source(source_id)
            if commercial_only:
                from fungis_bio_break.rights import supports_commercial_safe_execution

                exec_ok, reason = supports_commercial_safe_execution(spec)
                if not exec_ok:
                    statuses.append(
                        SourceStatus(
                            source=source_id,
                            status="error",
                            query=query,
                            error_code="rights_restricted",
                            message=f"Excluded by --commercial-safe: {reason}",
                            elapsed_ms=0,
                        )
                    )
                    continue
            connector = connector_for(source_id)
            ctx = CollectionContext(client=client, store=store, source=spec, options=options)
            started = time.perf_counter()
            try:
                result = getattr(connector, operation)(identifier, limit, ctx)
                records.extend(result.records)
                statuses.append(
                    SourceStatus(
                        source=source_id,
                        status="success" if result.records else "empty",
                        complete=result.complete,
                        query=query,
                        record_count=len(result.records),
                        request_urls=result.request_urls,
                        message=result.message,
                        elapsed_ms=round((time.perf_counter() - started) * 1000),
                    )
                )
            except ConnectorError as exc:
                statuses.append(
                    SourceStatus(
                        source=source_id,
                        status="error",
                        query=query,
                        request_urls=exc.request_urls,
                        error_code=exc.code,
                        message=exc.message,
                        elapsed_ms=round((time.perf_counter() - started) * 1000),
                    )
                )
            except Exception as exc:  # isolate one adapter without hiding its failure
                statuses.append(
                    SourceStatus(
                        source=source_id,
                        status="error",
                        query=query,
                        error_code="internal_error",
                        message=f"{type(exc).__name__}: {exc}",
                        elapsed_ms=round((time.perf_counter() - started) * 1000),
                    )
                )

    records_file = store.write_records(records)
    statuses_file = store.write_statuses(statuses)
    limitations = [
        "Records are source assertions, not reconciled biological truth.",
        "Empty, error, and not_verified states never establish biological absence.",
        "Results are bounded API responses, not complete database exports.",
        "Taxonomic names and cross-source identifiers are not silently merged or declared equivalent.",
        "Upstream rights and attribution requirements apply; review the source registry before redistribution.",
    ]
    from fungis_bio_break.schema_manifest import DEFAULT_MANIFEST_FILENAME, write_run_variables_manifest

    manifest = RunManifest(
        run_id=run_id,
        tool_version=__version__,
        command=f"{operation} {identifier}",
        query=query,
        started_at=started_at,
        completed_at=utc_now(),
        record_count=len(records),
        statuses=statuses,
        raw_files=store.raw_files,
        retrieval_events=store.retrieval_events,
        output_files=[records_file, statuses_file, DEFAULT_MANIFEST_FILENAME, "manifest.json"],
        limitations=limitations,
    )
    store.write_manifest(manifest)
    write_run_variables_manifest(store.run_dir, manifest=manifest, records=records)
    return store.run_dir, manifest
