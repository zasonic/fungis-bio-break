"""Load and validate the reviewed source registry."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from pathlib import Path

import yaml
from pydantic import TypeAdapter

from fungis_bio_break.models import SourceSpec


def registry_path() -> Path:
    try:
        return Path(str(files("fungis_bio_break").joinpath("data/sources.yaml")))
    except (TypeError, FileNotFoundError):
        return Path(__file__).resolve().parents[2] / "registry" / "sources.yaml"


@lru_cache(maxsize=1)
def load_sources() -> dict[str, SourceSpec]:
    path = registry_path()
    if not path.exists():
        path = Path(__file__).resolve().parents[2] / "registry" / "sources.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = TypeAdapter(list[SourceSpec]).validate_python(payload["sources"])
    result = {source.id: source for source in sources}
    if len(result) != len(sources):
        raise ValueError("Source registry contains duplicate IDs")
    return result


def get_source(source_id: str) -> SourceSpec:
    try:
        return load_sources()[source_id]
    except KeyError as exc:
        choices = ", ".join(sorted(load_sources()))
        raise ValueError(f"Unknown source '{source_id}'. Choose from: {choices}") from exc
