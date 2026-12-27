"""Offline tests for Wave 2 declarative versioned downloads (fbb fetch)."""

from __future__ import annotations

import hashlib

import httpx
import pytest

from fungis_bio_break.cli import run
from fungis_bio_break.fetch import fetch_recipe, load_recipes


def test_recipes_registry_references_valid_sources():
    recipes = load_recipes()
    assert len(recipes) >= 5
    assert "fypo-obo" in recipes
    assert recipes["fungamr-catalog"].license_verified is False


def test_fetch_blocks_unverified_license_by_default(tmp_path):
    with pytest.raises(ValueError, match="unverified license"):
        fetch_recipe("fungamr-catalog", output_dir=tmp_path)


def test_fetch_download_checksum_cache_and_resume(tmp_path):
    payload = b"format-version: 1.2\nontology: fypo\n"
    expected_sha = hashlib.sha256(payload).hexdigest()

    def handler(request):
        range_hdr = request.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            start = int(range_hdr.split("=")[1].rstrip("-"))
            return httpx.Response(
                206,
                content=payload[start:],
                headers={"Content-Length": str(len(payload) - start), "ETag": '"v1"'},
                request=request,
            )
        return httpx.Response(
            200,
            content=payload,
            headers={"Content-Length": str(len(payload)), "ETag": '"v1"'},
            request=request,
        )

    # Pre-seed a partial download to verify resume via Range header.
    part_dir = tmp_path / "fypo-obo" / "latest-obo"
    part_dir.mkdir(parents=True)
    (part_dir / "fypo.obo.part").write_bytes(payload[:10])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        out_dir, manifest = fetch_recipe("fypo-obo", output_dir=tmp_path, client=client)
        assert manifest.status == "downloaded"
        assert manifest.resumed_from_bytes == 10
        assert manifest.sha256 == expected_sha
        assert (out_dir / "fypo.obo").read_bytes() == payload
        assert (out_dir / "fetch-manifest.json").exists()

        # Second invocation reuses immutable file without hitting network.
        _, cached = fetch_recipe("fypo-obo", output_dir=tmp_path, client=client)
        assert cached.status == "cached"
        assert cached.sha256 == expected_sha


def test_fetch_enforces_max_bytes_ceiling(tmp_path):
    def handler(request):
        return httpx.Response(200, content=b"x" * 100, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="max_bytes ceiling"):
            fetch_recipe("fypo-obo", output_dir=tmp_path, max_bytes=20, client=client)


def test_fetch_cli_list_and_show(capsys):
    assert run(["fetch", "list", "--json"]) == 0
    out = capsys.readouterr().out
    assert '"fypo-obo"' in out
    assert run(["fetch", "show", "fypo-obo"]) == 0
    assert "fypo.obo" in capsys.readouterr().out


def test_fetch_retries_transient_503_and_recovers(tmp_path, monkeypatch):
    monkeypatch.setattr("fungis_bio_break.fetch.time.sleep", lambda _: None)
    attempts = 0

    def handler(request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, content=b"Backend.max_conn reached", request=request)
        return httpx.Response(200, content=b"format-version: 1.2\n", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        _, manifest = fetch_recipe("fypo-obo", output_dir=tmp_path, client=client)
    assert attempts == 2
    assert manifest.status == "downloaded"
    assert manifest.bytes == len(b"format-version: 1.2\n")

