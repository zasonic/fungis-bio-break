"""Shared assertion and provenance models.

These models normalize envelopes, not biological truth. Source-specific attributes and
raw responses are retained so that another researcher can audit every transformation.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

Status = Literal["success", "empty", "error", "not_verified"]


def utc_now() -> datetime:
    return datetime.now(UTC)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaxonAssertion(StrictModel):
    """A taxonomic statement made by one source, not a universal taxon identity."""

    scientific_name: str
    source: str
    source_taxon_id: str | None = None
    rank: str | None = None
    status: str | None = None
    match_type: str | None = None
    confidence: float | None = None
    ncbi_taxon_id: int | None = None
    gbif_usage_key: str | None = None
    gbif_checklist_key: str | None = None


class Provenance(StrictModel):
    source: str
    source_homepage: str
    request_url: str
    query: dict[str, Any]
    retrieved_at: datetime = Field(default_factory=utc_now)
    raw_path: str | None = None
    raw_sha256: str | None = None
    connector_version: str
    license_note: str


class AssertionRecord(StrictModel):
    """A source record wrapped in a common, non-truth-asserting envelope."""

    schema_version: str = "0.1.0"
    record_id: str
    source: str
    source_record_id: str
    record_type: str
    title: str | None = None
    source_url: str | None = None
    taxa: list[TaxonAssertion] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)
    provenance: Provenance


class SourceStatus(StrictModel):
    source: str
    status: Status
    complete: bool = False
    query: dict[str, Any]
    retrieved_at: datetime = Field(default_factory=utc_now)
    record_count: int = 0
    request_urls: list[str] = Field(default_factory=list)
    error_code: str | None = None
    message: str | None = None
    elapsed_ms: int | None = None


class SourceSpec(StrictModel):
    id: str
    name: str
    homepage: str
    documentation: str | None = None
    modalities: list[str]
    organism_groups: list[str] = Field(default_factory=lambda: ["fungi"])
    identifiers: list[str] = Field(default_factory=list)
    access: Literal["api", "download", "web", "mixed"]
    auth: Literal["none", "optional", "required", "varies", "unknown"]
    connector: Literal["live", "lookup", "download-only", "registry-only"]
    license: str
    license_verified: bool = False
    organism_scope: str = Field(validation_alias=AliasChoices("organism_scope", "fungi_scope"))
    notes: str = ""


class RunManifest(StrictModel):
    run_id: str
    tool: str = "Fungi's Bio Break"
    tool_version: str
    command: str
    query: dict[str, Any]
    started_at: datetime
    completed_at: datetime
    record_count: int
    statuses: list[SourceStatus]
    raw_files: list[dict[str, Any]]
    retrieval_events: list[dict[str, Any]]
    output_files: list[str]
    limitations: list[str]
