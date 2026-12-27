"""Wave 2: Declarative, checksum-verified, resumable versioned downloads.

Enforces byte ceilings, license verification gates, SHA-256 verification,
release DOI/version capture, and immutable local manifests.
"""

from __future__ import annotations

import hashlib
import time
from datetime import datetime
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Literal

import httpx
import yaml
from pydantic import Field, TypeAdapter

from fungis_bio_break import __version__
from fungis_bio_break.connectors.base import sanitize_url
from fungis_bio_break.models import StrictModel, utc_now
from fungis_bio_break.registry import load_sources


class DownloadRecipe(StrictModel):
    id: str
    source_id: str
    title: str
    version: str
    release_doi: str | None = None
    download_url: str
    filename: str
    media_type: str = "application/octet-stream"
    expected_sha256: str | None = None
    max_bytes: int = Field(gt=0)
    license: str
    license_verified: bool = False
    notes: str = ""


class FetchManifest(StrictModel):
    schema_version: str = "0.1.0"
    tool: str = "Fungi's Bio Break"
    tool_version: str = __version__
    recipe_id: str
    source_id: str
    title: str
    version: str
    release_doi: str | None = None
    download_url: str
    local_file: str
    media_type: str
    status: Literal["downloaded", "cached"]
    bytes: int
    max_bytes: int
    sha256: str
    expected_sha256: str | None = None
    checksum_pinned: bool
    checksum_verified: bool
    resumed_from_bytes: int = 0
    http_status: int | None = None
    etag: str | None = None
    last_modified: str | None = None
    license: str
    license_verified: bool
    retrieved_at: datetime = Field(default_factory=utc_now)
    limitations: list[str] = Field(default_factory=list)


def recipes_path() -> Path:
    try:
        return Path(str(files("fungis_bio_break").joinpath("data/recipes.yaml")))
    except (TypeError, FileNotFoundError):
        return Path(__file__).resolve().parents[2] / "registry" / "recipes.yaml"


@lru_cache(maxsize=1)
def load_recipes() -> dict[str, DownloadRecipe]:
    path = recipes_path()
    if not path.exists():
        path = Path(__file__).resolve().parents[2] / "registry" / "recipes.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    recipes = TypeAdapter(list[DownloadRecipe]).validate_python(payload["recipes"])
    known_sources = load_sources()
    result: dict[str, DownloadRecipe] = {}
    for recipe in recipes:
        if recipe.id in result:
            raise ValueError(f"Duplicate recipe id '{recipe.id}'")
        if recipe.source_id not in known_sources:
            raise ValueError(f"Recipe '{recipe.id}' references unknown source_id '{recipe.source_id}'")
        result[recipe.id] = recipe
    return result


def get_recipe(recipe_id: str) -> DownloadRecipe:
    recipes = load_recipes()
    try:
        return recipes[recipe_id]
    except KeyError as exc:
        choices = ", ".join(sorted(recipes))
        raise ValueError(f"Unknown recipe '{recipe_id}'. Choose from: {choices}") from exc


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def fetch_recipe(
    recipe_id: str,
    *,
    output_dir: Path,
    max_bytes: int | None = None,
    allow_unverified_license: bool = False,
    commercial_safe: bool = False,
    resume: bool = True,
    client: httpx.Client | None = None,
) -> tuple[Path, FetchManifest]:
    """Download a versioned release artifact with byte ceiling, resume, and SHA-256 verification."""

    recipe = get_recipe(recipe_id)
    if commercial_safe:
        from fungis_bio_break.rights import assess_recipe_commercial_safety

        ok, reason = assess_recipe_commercial_safety(recipe)
        if not ok:
            raise ValueError(f"Recipe '{recipe.id}' blocked by --commercial-safe: {reason}")
    if not recipe.license_verified and not allow_unverified_license:
        raise ValueError(
            f"Recipe '{recipe.id}' has an unverified license ('{recipe.license}'). "
            "Review upstream terms and pass --allow-unverified-license to proceed explicitly."
        )

    ceiling = max_bytes if max_bytes is not None else recipe.max_bytes
    if ceiling <= 0:
        raise ValueError("max_bytes must be a positive integer")

    target_dir = output_dir / recipe.id / recipe.version
    target_dir.mkdir(parents=True, exist_ok=True)
    final_path = target_dir / recipe.filename
    part_path = target_dir / f"{recipe.filename}.part"
    manifest_path = target_dir / "fetch-manifest.json"

    limitations = [
        "Upstream license and redistribution terms apply to the downloaded artifact.",
        "Pin both the release version/DOI and SHA-256 digest in downstream analyses.",
    ]
    if not recipe.expected_sha256:
        limitations.append("No upstream SHA-256 was pinned in the recipe; recorded digest reflects retrieved bytes.")

    # Reuse immutable existing artifact if already downloaded and valid.
    if final_path.exists():
        existing_size = final_path.stat().st_size
        if existing_size > ceiling:
            raise ValueError(
                f"Existing file {final_path} ({existing_size} bytes) exceeds max_bytes ceiling ({ceiling})"
            )
        existing_sha = _sha256_file(final_path)
        if recipe.expected_sha256 and existing_sha.lower() != recipe.expected_sha256.lower():
            raise ValueError(
                f"Existing file {final_path} SHA-256 mismatch: expected {recipe.expected_sha256}, got {existing_sha}"
            )
        manifest = FetchManifest(
            recipe_id=recipe.id,
            source_id=recipe.source_id,
            title=recipe.title,
            version=recipe.version,
            release_doi=recipe.release_doi,
            download_url=sanitize_url(recipe.download_url),
            local_file=final_path.name,
            media_type=recipe.media_type,
            status="cached",
            bytes=existing_size,
            max_bytes=ceiling,
            sha256=existing_sha,
            expected_sha256=recipe.expected_sha256,
            checksum_pinned=recipe.expected_sha256 is not None,
            checksum_verified=(
                recipe.expected_sha256 is not None and existing_sha.lower() == recipe.expected_sha256.lower()
            ),
            license=recipe.license,
            license_verified=recipe.license_verified,
            limitations=limitations,
        )
        manifest_path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
        from fungis_bio_break.schema_manifest import write_fetch_variables_manifest

        write_fetch_variables_manifest(target_dir, manifest=manifest)
        return target_dir, manifest

    owns_client = client is None
    http = client or httpx.Client(
        timeout=httpx.Timeout(60.0, connect=15.0),
        follow_redirects=True,
        headers={
            "User-Agent": (
                f"FungisBioBreak/{__version__} (+https://github.com/zasonic/fungis-bio-break; versioned fetcher)"
            )
        },
    )
    max_retries = 3
    resumed_from = 0
    written = 0
    http_status: int | None = None
    etag: str | None = None
    last_modified: str | None = None
    try:
        for attempt in range(max_retries):
            resumed_from = part_path.stat().st_size if (resume and part_path.exists()) else 0
            if resumed_from > ceiling:
                part_path.unlink(missing_ok=True)
                resumed_from = 0
            headers: dict[str, str] = {}
            if resumed_from > 0:
                headers["Range"] = f"bytes={resumed_from}-"
            try:
                with http.stream("GET", recipe.download_url, headers=headers) as response:
                    if response.status_code in {429, 500, 502, 503, 504} and attempt + 1 < max_retries:
                        retry_after = response.headers.get("Retry-After")
                        delay = (
                            min(float(retry_after), 10.0)
                            if retry_after and retry_after.isdigit()
                            else 0.5 * (2**attempt)
                        )
                        time.sleep(delay)
                        continue
                    response.raise_for_status()
                    if resumed_from > 0 and response.status_code == 206:
                        mode = "ab"
                        written = resumed_from
                    else:
                        mode = "wb"
                        resumed_from = 0
                        written = 0

                    content_length = response.headers.get("Content-Length")
                    if content_length and content_length.isdigit():
                        projected = written + int(content_length)
                        if projected > ceiling:
                            raise ValueError(
                                f"Upstream Content-Length ({projected} bytes) exceeds max_bytes ceiling "
                                f"({ceiling} bytes)"
                            )

                    with part_path.open(mode) as handle:
                        for chunk in response.iter_bytes(chunk_size=65536):
                            written += len(chunk)
                            if written > ceiling:
                                handle.close()
                                part_path.unlink(missing_ok=True)
                                raise ValueError(
                                    f"Download aborted: streamed bytes ({written}) exceeded max_bytes ceiling "
                                    f"({ceiling})"
                                )
                            handle.write(chunk)

                    http_status = response.status_code
                    etag = response.headers.get("ETag")
                    last_modified = response.headers.get("Last-Modified")
                    break
            except httpx.TransportError:
                if attempt + 1 < max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise
    finally:
        if owns_client:
            http.close()

    digest = _sha256_file(part_path)
    if recipe.expected_sha256 and digest.lower() != recipe.expected_sha256.lower():
        part_path.unlink(missing_ok=True)
        raise ValueError(
            f"SHA-256 verification failed for '{recipe.id}': expected {recipe.expected_sha256}, got {digest}"
        )

    part_path.replace(final_path)
    manifest = FetchManifest(
        recipe_id=recipe.id,
        source_id=recipe.source_id,
        title=recipe.title,
        version=recipe.version,
        release_doi=recipe.release_doi,
        download_url=sanitize_url(recipe.download_url),
        local_file=final_path.name,
        media_type=recipe.media_type,
        status="downloaded",
        bytes=written,
        max_bytes=ceiling,
        sha256=digest,
        expected_sha256=recipe.expected_sha256,
        checksum_pinned=recipe.expected_sha256 is not None,
        checksum_verified=(recipe.expected_sha256 is not None and digest.lower() == recipe.expected_sha256.lower()),
        resumed_from_bytes=resumed_from,
        http_status=http_status,
        etag=etag,
        last_modified=last_modified,
        license=recipe.license,
        license_verified=recipe.license_verified,
        limitations=limitations,
    )
    manifest_path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    from fungis_bio_break.schema_manifest import write_fetch_variables_manifest

    write_fetch_variables_manifest(target_dir, manifest=manifest)
    return target_dir, manifest
