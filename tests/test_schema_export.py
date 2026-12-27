import json
from pathlib import Path

from jsonschema import Draft202012Validator

from fungis_bio_break.models import AssertionRecord, Provenance

ROOT = Path(__file__).resolve().parents[1]


def test_exported_record_schema_validates_a_real_model_instance():
    schema = json.loads((ROOT / "schemas/assertion-record.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    record = AssertionRecord(
        record_id="example:123",
        source="example",
        source_record_id="123",
        record_type="test",
        provenance=Provenance(
            source="example",
            source_homepage="https://example.org",
            request_url="https://example.org/api",
            query={},
            connector_version="0.1.0",
            license_note="Test only",
        ),
    )
    Draft202012Validator(schema).validate(record.model_dump(mode="json"))


def test_all_exported_schemas_are_draft_2020_12_valid():
    paths = sorted((ROOT / "schemas").glob("*.schema.json"))
    assert len(paths) == 7
    for path in paths:
        Draft202012Validator.check_schema(json.loads(path.read_text()))


def test_v03_exported_schemas_validate_real_instances():
    from fungis_bio_break.crosswalk import CrosswalkReport
    from fungis_bio_break.fetch import FetchManifest, load_recipes

    recipe = next(iter(load_recipes().values()))
    recipe_schema = json.loads((ROOT / "schemas/download-recipe.schema.json").read_text())
    Draft202012Validator(recipe_schema).validate(recipe.model_dump(mode="json"))

    manifest = FetchManifest(
        recipe_id=recipe.id,
        source_id=recipe.source_id,
        title=recipe.title,
        version=recipe.version,
        download_url=recipe.download_url,
        local_file=recipe.filename,
        media_type=recipe.media_type,
        status="downloaded",
        bytes=10,
        max_bytes=100,
        sha256="a" * 64,
        checksum_pinned=False,
        checksum_verified=False,
        license=recipe.license,
        license_verified=recipe.license_verified,
    )
    fetch_schema = json.loads((ROOT / "schemas/fetch-manifest.schema.json").read_text())
    Draft202012Validator(fetch_schema).validate(manifest.model_dump(mode="json"))

    report = CrosswalkReport(
        run_id="run-1",
        mapping_set_version="run-1-v1",
        mapping_count=0,
        conflict_count=0,
        mappings=[],
        conflicts=[],
        limitations=[],
    )
    cw_schema = json.loads((ROOT / "schemas/crosswalk-report.schema.json").read_text())
    Draft202012Validator(cw_schema).validate(report.model_dump(mode="json"))

