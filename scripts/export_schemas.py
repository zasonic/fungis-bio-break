#!/usr/bin/env python3
"""Export Pydantic models as versioned JSON Schema documents."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fungis_bio_break.crosswalk import CrosswalkReport  # noqa: E402
from fungis_bio_break.feeds import FeedCrawlReport, FeedSpec  # noqa: E402
from fungis_bio_break.fetch import DownloadRecipe, FetchManifest  # noqa: E402
from fungis_bio_break.migrate import MigrationBundleManifest  # noqa: E402
from fungis_bio_break.models import AssertionRecord, RunManifest, SourceSpec, SourceStatus  # noqa: E402
from fungis_bio_break.models_hub import ModelSpec  # noqa: E402
from fungis_bio_break.packs import DomainPack, PackRunManifest  # noqa: E402
from fungis_bio_break.pharma.fda import RegulatoryCompletenessReport  # noqa: E402
from fungis_bio_break.pharma.models import (  # noqa: E402
    BayesianConfidenceAssessment,
    CanonicalDrug,
    OutcomeClassification,
    PICOTSExtraction,
    ResearchLifecycleReport,
)
from fungis_bio_break.verify import VerificationReport  # noqa: E402

MODELS = {
    "assertion-record.schema.json": AssertionRecord,
    "bayesian-confidence.schema.json": BayesianConfidenceAssessment,
    "canonical-drug.schema.json": CanonicalDrug,
    "crosswalk-report.schema.json": CrosswalkReport,
    "domain-pack.schema.json": DomainPack,
    "download-recipe.schema.json": DownloadRecipe,
    "feed-crawl-report.schema.json": FeedCrawlReport,
    "feed-spec.schema.json": FeedSpec,
    "fetch-manifest.schema.json": FetchManifest,
    "migration-bundle-manifest.schema.json": MigrationBundleManifest,
    "model-spec.schema.json": ModelSpec,
    "outcome-classification.schema.json": OutcomeClassification,
    "pack-run-manifest.schema.json": PackRunManifest,
    "picots-extraction.schema.json": PICOTSExtraction,
    "regulatory-completeness.schema.json": RegulatoryCompletenessReport,
    "research-lifecycle-report.schema.json": ResearchLifecycleReport,
    "run-manifest.schema.json": RunManifest,
    "source-spec.schema.json": SourceSpec,
    "source-status.schema.json": SourceStatus,
    "verification-report.schema.json": VerificationReport,
}


def main() -> None:
    for filename, model in MODELS.items():
        schema = model.model_json_schema()
        schema["$id"] = f"https://raw.githubusercontent.com/zasonic/fungis-bio-break/main/schemas/{filename}"
        destination = ROOT / "schemas" / filename
        destination.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {destination.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
