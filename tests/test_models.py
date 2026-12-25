from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fungis_bio_break.models import AssertionRecord, Provenance, SourceStatus


def provenance():
    return Provenance(
        source="example",
        source_homepage="https://example.org",
        request_url="https://example.org/api",
        query={},
        retrieved_at=datetime.now(UTC),
        connector_version="0.1.0",
        license_note="Check upstream",
    )


def test_record_id_is_namespaced_not_a_new_global_identifier():
    record = AssertionRecord(
        record_id="example:123",
        source="example",
        source_record_id="123",
        record_type="test",
        provenance=provenance(),
    )
    assert record.source_record_id == "123"
    assert record.record_id == "example:123"


def test_source_status_rejects_ambiguous_status():
    with pytest.raises(ValidationError):
        SourceStatus(source="example", status="no_data", query={})
