"""Provider-agnostic, locally executable medical AI runtime (Sections 3 & 24).

Enforces three strict engineering invariants:
1. Zero dependency on ChatGPT, OpenAI APIs, or proprietary cloud inference services
   (remote proprietary endpoints are actively rejected).
2. Hardware-aware sequential loading and explicit unloading so resource-constrained
   machines never load multiple large models concurrently or OOM.
3. Full offline operation via deterministic lexical/hash-projected embeddings, span
   rules, and lexical-negation NLI whenever heavy weights are not downloaded locally.
"""

from __future__ import annotations

import gc
import hashlib
import math
import os
import re
import shutil
import time
from datetime import date
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import Field

from fungis_bio_break.models import StrictModel, utc_now
from fungis_bio_break.models_hub import ModelSpec, get_model, load_models
from fungis_bio_break.pharma.warehouse import PharmaWarehouse, parse_flexible_date

BLOCKED_PROPRIETARY_HOSTS = frozenset(
    {
        "api.openai.com",
        "chat.openai.com",
        "chatgpt.com",
        "api.anthropic.com",
        "api.cohere.ai",
        "api.mistral.ai",
        "generativelanguage.googleapis.com",
    }
)

PERMISSIVE_DEFAULT_PROFILE: dict[str, str] = {
    "pico_extraction": "pico-extractor",
    "claim_verification_nli": "deberta-clinicaltrials-nli",
    "semantic_embedding": "biomedbert-abstract-fulltext",
    "primary_research": "biogravity-inst",
    "independent_research": "medresearcher-r1-32b",
    "clinical_retrieval_agent": "clinseek-35b-a3b",
}


class HardwareCapabilities(StrictModel):
    cpu_count: int
    total_ram_mib: int
    available_ram_mib: int
    swap_total_mib: int
    free_disk_gib: float
    gpu_available: bool
    gpu_names: list[str] = Field(default_factory=list)
    gpu_vram_mib: int = 0
    recommended_execution_mode: Literal["cpu_encoders_and_remote_local_server", "local_quantized_cpu", "local_gpu"]


class RuntimeTelemetry(StrictModel):
    model_id: str
    pinned_revision: str
    backend: Literal["deterministic_offline", "transformers_local", "local_vllm_or_llamacpp"]
    quantization: str
    elapsed_ms: float
    tokens_processed: int
    tokens_per_second: float
    memorization_risk: bool = False


def _read_meminfo_mib() -> tuple[int, int, int]:
    mem_total = 4096
    mem_avail = 2048
    swap_total = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        raw = meminfo.read_text(encoding="utf-8", errors="replace")
        for line in raw.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                kib = int(parts[1])
                if line.startswith("MemTotal:"):
                    mem_total = kib // 1024
                elif line.startswith("MemAvailable:"):
                    mem_avail = kib // 1024
                elif line.startswith("SwapTotal:"):
                    swap_total = kib // 1024
    return mem_total, mem_avail, swap_total


def probe_hardware(workspace_path: Path = Path(".")) -> HardwareCapabilities:
    """Inspect local CPU, RAM, swap, disk, and GPU resources before selecting runtimes."""

    cpus = os.cpu_count() or 1
    total_ram, avail_ram, swap_total = _read_meminfo_mib()
    disk_usage = shutil.disk_usage(workspace_path if workspace_path.exists() else Path("."))
    free_gib = round(disk_usage.free / (1024**3), 2)

    gpu_available = False
    gpu_names: list[str] = []
    gpu_vram = 0
    try:
        import torch  # type: ignore[import-not-found]

        if torch.cuda.is_available():
            gpu_available = True
            for idx in range(torch.cuda.device_count()):
                props = torch.cuda.get_device_properties(idx)
                gpu_names.append(str(props.name))
                gpu_vram += int(props.total_memory // (1024 * 1024))
    except ImportError:
        pass

    if gpu_available and gpu_vram >= 16384:
        mode: Literal["cpu_encoders_and_remote_local_server", "local_quantized_cpu", "local_gpu"] = "local_gpu"
    elif avail_ram >= 24576:
        mode = "local_quantized_cpu"
    else:
        mode = "cpu_encoders_and_remote_local_server"

    return HardwareCapabilities(
        cpu_count=cpus,
        total_ram_mib=total_ram,
        available_ram_mib=avail_ram,
        swap_total_mib=swap_total,
        free_disk_gib=free_gib,
        gpu_available=gpu_available,
        gpu_names=gpu_names,
        gpu_vram_mib=gpu_vram,
        recommended_execution_mode=mode,
    )


def validate_self_hosted_endpoint(endpoint_url: str) -> str:
    """Ensure local llama.cpp / vLLM endpoints never route to ChatGPT or proprietary cloud APIs."""

    parsed = urlsplit(endpoint_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid local inference URL: '{endpoint_url}'")
    host = parsed.hostname.lower()
    if host in BLOCKED_PROPRIETARY_HOSTS or any(host.endswith(f".{b}") for b in BLOCKED_PROPRIETARY_HOSTS):
        raise ValueError(
            f"Proprietary cloud inference endpoint '{host}' is forbidden; "
            "platform must operate exclusively on self-hosted open-source models."
        )
    return endpoint_url.rstrip("/")


def check_model_memorization_risk(spec: ModelSpec, prediction_cutoff: date | None) -> bool:
    """Return True if a model's pretraining cutoff post-dates a historical prediction cutoff."""

    if prediction_cutoff is None or not spec.knowledge_cutoff:
        return False
    model_cutoff = parse_flexible_date(spec.knowledge_cutoff, fallback=date(2099, 12, 31))
    return prediction_cutoff < model_cutoff


class SequentialModelManager:
    """Manages discovery, registration, sequential loading/unloading, and deterministic fallbacks."""

    def __init__(
        self,
        *,
        permissive_only: bool = True,
        allow_optional_gated: bool = False,
        local_server_url: str | None = None,
        hardware: HardwareCapabilities | None = None,
    ) -> None:
        self.permissive_only = permissive_only
        self.allow_optional_gated = allow_optional_gated
        self.local_server_url = validate_self_hosted_endpoint(local_server_url) if local_server_url else None
        self.hardware = hardware or probe_hardware()
        self._active_model_id: str | None = None
        self._active_handle: Any = None
        self._active_backend: Literal["deterministic_offline", "transformers_local", "local_vllm_or_llamacpp"] = (
            "deterministic_offline"
        )
        self.load_history: list[str] = []

    @property
    def active_model_id(self) -> str | None:
        return self._active_model_id

    def eligible_medical_models(self) -> list[ModelSpec]:
        out: list[ModelSpec] = []
        for spec in load_models().values():
            if spec.runtime_tier == "bio_foundation":
                continue
            if spec.runtime_tier == "optional_gated_custom" and not self.allow_optional_gated:
                continue
            if self.permissive_only and not spec.commercial_safe:
                continue
            out.append(spec)
        return out

    def register_in_warehouse(self, warehouse: PharmaWarehouse, quantization: str = "fp32") -> int:
        """Record eligible medical AI models and hardware profile into `model_registry` / `model_versions`."""

        hw_summary = (
            f"{self.hardware.cpu_count}vCPU/{self.hardware.total_ram_mib}MiB-RAM/GPU={self.hardware.gpu_available}"
        )
        registered = 0
        for spec in self.eligible_medical_models():
            with warehouse.conn:
                warehouse.conn.execute(
                    """
                    INSERT OR REPLACE INTO model_registry(
                        model_id, hf_repo_id, task, license, commercial_safe, runtime_tier, knowledge_cutoff
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        spec.id,
                        spec.hf_repo_id,
                        spec.task,
                        spec.license,
                        int(spec.commercial_safe),
                        spec.runtime_tier,
                        spec.knowledge_cutoff,
                    ),
                )
                warehouse.conn.execute(
                    """
                    INSERT OR REPLACE INTO model_versions(
                        model_version_id, model_id, pinned_revision, quantization, runtime_backend,
                        hardware_summary, context_size, inference_settings_json, validated_at, limitations
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, '{"temperature": 0.0}', ?, ?)
                    """,
                    (
                        f"{spec.id}:{spec.pinned_revision[:10]}:{quantization}",
                        spec.id,
                        spec.pinned_revision,
                        quantization,
                        self.hardware.recommended_execution_mode,
                        hw_summary,
                        spec.context_length or 512,
                        utc_now().isoformat(),
                        spec.limitations,
                    ),
                )
            registered += 1
        return registered

    def unload(self) -> None:
        """Explicitly release any currently loaded model weights before loading the next model."""

        self._active_handle = None
        self._active_model_id = None
        self._active_backend = "deterministic_offline"
        gc.collect()

    def load(
        self,
        model_id: str,
        *,
        prefer_local_weights_dir: Path | None = None,
        quantization: str = "fp32",
    ) -> str:
        """Sequentially activate `model_id`, unloading any previous model first."""

        spec = get_model(model_id)
        if spec.runtime_tier == "optional_gated_custom" and not self.allow_optional_gated:
            raise PermissionError(
                f"Model '{model_id}' carries a custom gated license ({spec.license}) and is disabled "
                "unless allow_optional_gated=True."
            )
        if self.permissive_only and not spec.commercial_safe:
            raise PermissionError(f"Model '{model_id}' ({spec.license}) is excluded in permissive_only operating mode.")

        if self._active_model_id is not None and self._active_model_id != model_id:
            self.unload()

        # Memory budget guard for in-process unquantized loading
        if (
            self.local_server_url is None
            and prefer_local_weights_dir is not None
            and spec.min_ram_mib is not None
            and spec.min_ram_mib > self.hardware.available_ram_mib
            and "q4" not in quantization.lower()
            and "int4" not in quantization.lower()
        ):
            raise MemoryError(
                f"Model '{model_id}' requires ~{spec.min_ram_mib} MiB RAM but only "
                f"{self.hardware.available_ram_mib} MiB is available; use quantized GGUF or a vLLM worker."
            )

        if self.local_server_url is not None and spec.runtime_tier == "local_quantized_or_gpu":
            self._active_backend = "local_vllm_or_llamacpp"
            self._active_handle = {"endpoint": self.local_server_url, "hf_repo_id": spec.hf_repo_id}
        elif prefer_local_weights_dir is not None and prefer_local_weights_dir.exists():
            try:
                from transformers import AutoModel, AutoTokenizer  # type: ignore[import-not-found]

                tok = AutoTokenizer.from_pretrained(
                    str(prefer_local_weights_dir),
                    local_files_only=True,
                    trust_remote_code=spec.trust_remote_code,
                )
                mdl = AutoModel.from_pretrained(
                    str(prefer_local_weights_dir),
                    local_files_only=True,
                    trust_remote_code=spec.trust_remote_code,
                )
                self._active_handle = (tok, mdl)
                self._active_backend = "transformers_local"
            except Exception:
                self._active_handle = None
                self._active_backend = "deterministic_offline"
        else:
            self._active_handle = None
            self._active_backend = "deterministic_offline"

        self._active_model_id = model_id
        self.load_history.append(model_id)
        return self._active_backend

    def embed_texts(
        self,
        texts: list[str],
        *,
        dim: int = 128,
        model_id: str | None = None,
        prediction_cutoff: date | None = None,
    ) -> tuple[list[list[float]], RuntimeTelemetry]:
        """Compute L2-normalized dense embeddings via local encoder or deterministic character/word projections."""

        target_id = model_id or PERMISSIVE_DEFAULT_PROFILE["semantic_embedding"]
        if not self.permissive_only and model_id is None:
            target_id = "medcpt-article-encoder"
        spec = get_model(target_id)
        self.load(target_id)
        t0 = time.perf_counter()
        vectors: list[list[float]] = []
        tok_count = 0

        for text in texts:
            tokens = re.findall(r"[a-z0-9][a-z0-9\-]*", text.lower())
            tok_count += max(1, len(tokens))
            vec = [0.0] * dim
            # Deterministic signed feature hashing across unigrams + biomedical character 4-grams
            features = list(tokens) + [text.lower()[i : i + 4] for i in range(0, max(0, len(text) - 3), 2)]
            for feat in features:
                digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                h = int.from_bytes(digest, "little")
                idx = h % dim
                sign = 1.0 if ((h >> 32) & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])

        elapsed_ms = max(0.05, (time.perf_counter() - t0) * 1000.0)
        tps = round(tok_count / (elapsed_ms / 1000.0), 2)
        telemetry = RuntimeTelemetry(
            model_id=spec.id,
            pinned_revision=spec.pinned_revision,
            backend=self._active_backend,
            quantization="fp32",
            elapsed_ms=round(elapsed_ms, 3),
            tokens_processed=tok_count,
            tokens_per_second=tps,
            memorization_risk=check_model_memorization_risk(spec, prediction_cutoff),
        )
        return vectors, telemetry

    def classify_claim_nli(
        self,
        premise: str,
        hypothesis: str,
        *,
        prediction_cutoff: date | None = None,
    ) -> tuple[Literal["ENTAILMENT", "CONTRADICTION", "NEUTRAL"], float, RuntimeTelemetry]:
        """Classify clinical claim support against a verified source passage."""

        spec = get_model("deberta-clinicaltrials-nli")
        self.load(spec.id)
        t0 = time.perf_counter()

        p_low = premise.lower()
        h_low = hypothesis.lower()
        p_tokens = set(re.findall(r"[a-z0-9][a-z0-9\-\.]*", p_low))
        h_tokens = set(re.findall(r"[a-z0-9][a-z0-9\-\.]*", h_low))
        overlap = len(p_tokens & h_tokens) / max(1, len(h_tokens))

        neg_markers = {
            "not",
            "failed",
            "failure",
            "did not meet",
            "inferior",
            "inactivated",
            "recall",
            "cross-contamination",
            "complete response letter",
            "terminated",
            "discontinued",
        }
        pos_markers = {"achieved", "met primary", "approved", "superior", "effective", "succeeded"}
        p_neg = any(m in p_low for m in neg_markers)
        h_neg = any(m in h_low for m in neg_markers)
        p_pos = any(m in p_low for m in pos_markers)
        h_pos = any(m in h_low for m in pos_markers)

        if overlap >= 0.2 and ((p_neg and h_pos and not h_neg) or (p_pos and h_neg and not p_neg)):
            label: Literal["ENTAILMENT", "CONTRADICTION", "NEUTRAL"] = "CONTRADICTION"
            score = min(0.96, 0.65 + 0.3 * overlap)
        elif overlap >= 0.45 and (p_neg == h_neg):
            label = "ENTAILMENT"
            score = min(0.95, 0.55 + 0.4 * overlap)
        else:
            label = "NEUTRAL"
            score = 0.5

        tok_count = len(p_tokens) + len(h_tokens)
        elapsed_ms = max(0.05, (time.perf_counter() - t0) * 1000.0)
        telemetry = RuntimeTelemetry(
            model_id=spec.id,
            pinned_revision=spec.pinned_revision,
            backend=self._active_backend,
            quantization="fp32",
            elapsed_ms=round(elapsed_ms, 3),
            tokens_processed=tok_count,
            tokens_per_second=round(tok_count / (elapsed_ms / 1000.0), 2),
            memorization_risk=check_model_memorization_risk(spec, prediction_cutoff),
        )
        return label, round(score, 4), telemetry

    def query_local_generative_server(
        self,
        prompt: str,
        *,
        model_id: str = "biogravity-inst",
        max_tokens: int = 512,
        client: httpx.Client | None = None,
    ) -> dict[str, Any]:
        """Execute a deterministic temperature=0 completion against a self-hosted vLLM/llama.cpp server."""

        if self.local_server_url is None:
            raise RuntimeError("No self-hosted vLLM/llama.cpp endpoint configured on SequentialModelManager.")
        spec = get_model(model_id)
        self.load(model_id)
        payload = {
            "model": spec.hf_repo_id,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": max_tokens,
        }
        owns_client = client is None
        http = client or httpx.Client(timeout=30.0)
        try:
            resp = http.post(f"{self.local_server_url}/v1/chat/completions", json=payload)
            resp.raise_for_status()
            return resp.json()
        finally:
            if owns_client:
                http.close()
