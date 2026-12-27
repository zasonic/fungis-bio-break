"""Curated Hugging Face biological foundation model registry and zero-weight provenance inspector."""

from __future__ import annotations

import re
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, TypeAdapter, model_validator

from fungis_bio_break.models import RunManifest, StrictModel
from fungis_bio_break.runner import execute

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")


class ModelSpec(StrictModel):
    id: str
    hf_repo_id: str
    repo_type: Literal["model", "dataset"] = "model"
    title: str
    task: str
    modality: str
    architecture: str
    parameter_scale: str
    organism_groups: list[str] = Field(min_length=1)
    domain_packs: list[str] = Field(default_factory=list)
    pinned_revision: str
    license: str
    license_verified: bool = False
    commercial_safe: bool = False
    trust_remote_code: bool = False
    upstream_code_url: str | None = None
    input_format: str
    output_format: str
    limitations: str
    runtime_tier: Literal["cpu_encoder", "local_quantized_or_gpu", "optional_gated_custom", "bio_foundation"] = (
        "bio_foundation"
    )
    quantization_options: list[str] = Field(default_factory=lambda: ["fp32", "fp16"])
    context_length: int | None = None
    min_ram_mib: int | None = None
    knowledge_cutoff: str | None = None

    @model_validator(mode="after")
    def _check_invariants(self) -> ModelSpec:
        if not SHA1_RE.fullmatch(self.pinned_revision):
            raise ValueError(f"Model '{self.id}' pinned_revision must be a 40-char lowercase hex SHA")
        if "/" not in self.hf_repo_id or len(self.hf_repo_id.split("/")) != 2:
            raise ValueError(f"Model '{self.id}' hf_repo_id must be '<owner>/<repo>'")
        if self.commercial_safe:
            if not self.license_verified:
                raise ValueError(f"Model '{self.id}' cannot be commercial_safe=True with license_verified=False")
            lower = self.license.lower()
            if "by-nc" in lower or "non-commercial" in lower or "noncommercial" in lower:
                raise ValueError(f"Model '{self.id}' cannot be commercial_safe=True with non-commercial license")
        return self


def models_registry_path() -> Path:
    try:
        return Path(str(files("fungis_bio_break").joinpath("data/models.yaml")))
    except (TypeError, FileNotFoundError):
        return Path(__file__).resolve().parents[2] / "registry" / "models.yaml"


@lru_cache(maxsize=1)
def load_models() -> dict[str, ModelSpec]:
    path = models_registry_path()
    if not path.exists():
        path = Path(__file__).resolve().parents[2] / "registry" / "models.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    specs = TypeAdapter(list[ModelSpec]).validate_python(payload["models"])

    # Lazy import to avoid circular dependency when packs.py queries models_for_pack
    from fungis_bio_break.packs import load_packs

    known_packs = set(load_packs())
    result: dict[str, ModelSpec] = {}
    for spec in specs:
        if spec.id in result:
            raise ValueError(f"Duplicate model id '{spec.id}' in models.yaml")
        for pack_id in spec.domain_packs:
            if pack_id not in known_packs:
                raise ValueError(f"Model '{spec.id}' references unknown domain pack '{pack_id}'")
        result[spec.id] = spec
    return result


def get_model(model_id: str) -> ModelSpec:
    models = load_models()
    try:
        return models[model_id]
    except KeyError as exc:
        choices = ", ".join(sorted(models))
        raise ValueError(f"Unknown model '{model_id}'. Choose from: {choices}") from exc


def models_for_pack(pack_id: str, *, commercial_safe_only: bool = False) -> list[ModelSpec]:
    return [
        m
        for m in load_models().values()
        if pack_id in m.domain_packs and (not commercial_safe_only or m.commercial_safe)
    ]


def inspect_model(
    model_or_repo: str,
    *,
    use_pinned: bool = True,
    commercial_safe: bool = False,
    output_root: Path = Path("runs"),
) -> tuple[Path, RunManifest, ModelSpec | None]:
    """Execute a zero-weight provenance lookup on Hugging Face Hub for a curated ID or raw repo."""

    models = load_models()
    spec = models.get(model_or_repo)
    if spec is None:
        # Also match by hf_repo_id if caller passed e.g. 'imageomics/bioclip-2'
        for candidate in models.values():
            if candidate.hf_repo_id.casefold() == model_or_repo.strip().casefold():
                spec = candidate
                break

    if spec is not None:
        if commercial_safe and not spec.commercial_safe:
            raise ValueError(
                f"Model '{spec.id}' ({spec.hf_repo_id}) is excluded under --commercial-safe "
                f"(license: {spec.license})"
            )
        prefix = "dataset:" if spec.repo_type == "dataset" else "model:"
        rev = f"@{spec.pinned_revision}" if use_pinned else ""
        identifier = f"{prefix}{spec.hf_repo_id}{rev}"
    else:
        identifier = model_or_repo.strip()

    run_dir, manifest = execute(
        "lookup",
        ["huggingface-hub"],
        identifier,
        limit=10,
        output_root=output_root,
        options={"commercial_safe": commercial_safe} if commercial_safe else {},
    )
    return run_dir, manifest, spec
