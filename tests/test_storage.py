import json

from fungis_bio_break.storage import RunStore, sha256_bytes


def test_raw_content_is_hashed_and_never_overwritten(tmp_path):
    store = RunStore(tmp_path / "run")
    first = store.save_raw("gbif", "response", "https://api.gbif.org/v1/species/match", b'{"value": 1}')
    second = store.save_raw("gbif", "different-operation", "https://api.gbif.org/v1/species/match", b'{"value": 1}')
    assert first["sha256"] == sha256_bytes(b'{"value": 1}')
    assert first["path"] == second["path"]
    assert len(store.raw_files) == 1
    assert len(store.retrieval_events) == 2
    assert (store.run_dir / first["path"]).read_bytes() == b'{"value": 1}'


def test_empty_records_file_is_valid_and_statuses_remain_explicit(tmp_path):
    store = RunStore(tmp_path / "run")
    assert store.write_records([]) == "records.jsonl"
    assert (store.run_dir / "records.jsonl").read_text() == ""
    store.write_json("status-summary.json", {"status": "empty"})
    assert json.loads((store.run_dir / "status-summary.json").read_text())["status"] == "empty"
