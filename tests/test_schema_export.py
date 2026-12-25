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
    for path in (ROOT / "schemas").glob("*.schema.json"):
        Draft202012Validator.check_schema(json.loads(path.read_text()))
