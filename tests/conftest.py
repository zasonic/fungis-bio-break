from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from fungis_bio_break.connectors.base import CollectionContext
from fungis_bio_break.models import SourceSpec
from fungis_bio_break.storage import RunStore


@pytest.fixture
def source_spec() -> SourceSpec:
    return SourceSpec(
        id="test-source",
        name="Test source",
        homepage="https://example.org",
        modalities=["taxonomy"],
        access="api",
        auth="none",
        connector="live",
        license="Test fixture only",
        organism_scope="Fungi",
    )


@pytest.fixture
def make_context(tmp_path: Path, source_spec: SourceSpec):
    def factory(handler, source: SourceSpec | None = None, options: dict | None = None) -> CollectionContext:
        client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
        return CollectionContext(
            client=client,
            store=RunStore(tmp_path / "run"),
            source=source or source_spec,
            options=options or {},
        )

    return factory
