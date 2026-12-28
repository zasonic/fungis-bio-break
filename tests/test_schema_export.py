import json
from pathlib import Path

from jsonschema import Draft202012Validator

from fungis_bio_break.models import AssertionRecord, Provenance, utc_now

ROOT = Path(__file__).resolve().parents[1]


def test_exported_record_schema_validates_a_real_model_instance():
    schema = json.loads((ROOT / "schemas/assertion-record.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    record = AssertionRecord(
        record_id="gbif:123",
        source="gbif",
        source_record_id="123",
        record_type="taxon",
        provenance=Provenance(
            source="gbif",
            source_homepage="https://www.gbif.org",
            request_url="https://api.gbif.org/v1/species/match",
            query={},
            connector_version="0.8.0",
            license_note="CC BY 4.0",
        ),
    )
    Draft202012Validator(schema).validate(record.model_dump(mode="json"))


def test_all_exported_schemas_are_draft_2020_12_valid():
    paths = sorted((ROOT / "schemas").glob("*.schema.json"))
    assert len(paths) == 20
    for path in paths:
        Draft202012Validator.check_schema(json.loads(path.read_text()))


def test_v03_v04_v05_exported_schemas_validate_real_instances():
    from fungis_bio_break.crosswalk import CrosswalkReport
    from fungis_bio_break.fetch import FetchManifest, load_recipes
    from fungis_bio_break.models_hub import load_models
    from fungis_bio_break.packs import PackRunManifest, load_packs
    from fungis_bio_break.verify import VerificationReport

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

    pack = next(iter(load_packs().values()))
    pack_schema = json.loads((ROOT / "schemas/domain-pack.schema.json").read_text())
    Draft202012Validator(pack_schema).validate(pack.model_dump(mode="json"))

    now = utc_now()
    pack_manifest = PackRunManifest(
        pack_run_id="pack-mycorrhizal-ecology-1",
        pack_id=pack.id,
        pack_title=pack.title,
        pack_version=pack.version,
        taxon_name="Pleurotus ostreatus",
        gbif_kingdom=pack.default_gbif_kingdom,
        limit=2,
        started_at=now,
        completed_at=now,
        resolve_run_id="res-1",
        resolve_run_dir="resolve/res-1",
        resolve_record_count=0,
        resolve_statuses=[],
        collect_run_id="col-1",
        collect_run_dir="collect/col-1",
        collect_record_count=0,
        collect_statuses=[],
        crosswalk_sssom_path="resolve/res-1/crosswalk.sssom.tsv",
        crosswalk_conflicts_path="resolve/res-1/crosswalk-conflicts.json",
        crosswalk_mapping_count=0,
        crosswalk_conflict_count=0,
        citation_files=[],
        degraded_sources=[],
        lookup_sources=pack.lookup_sources,
        recommended_recipes=[],
        reference_sources=[],
        rights_notes=pack.rights_notes,
        limitations=pack.limitations,
    )
    pack_run_schema = json.loads((ROOT / "schemas/pack-run-manifest.schema.json").read_text())
    Draft202012Validator(pack_run_schema).validate(pack_manifest.model_dump(mode="json"))

    model_spec = next(iter(load_models().values()))
    model_schema = json.loads((ROOT / "schemas/model-spec.schema.json").read_text())
    Draft202012Validator(model_schema).validate(model_spec.model_dump(mode="json"))

    ver_report = VerificationReport(
        target_path="runs/gbif-pleurotus",
        artifact_type="run",
        verified=True,
        sha256_verified_files=1,
        record_count=2,
    )
    ver_schema = json.loads((ROOT / "schemas/verification-report.schema.json").read_text())
    Draft202012Validator(ver_schema).validate(ver_report.model_dump(mode="json"))
