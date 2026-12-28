"""Immutable raw snapshots and deterministic JSONL run outputs."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from fungis_bio_break.models import AssertionRecord, RunManifest


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _safe_label(value: str) -> str:
    label = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-.")
    return label[:80] or "response"


class RunStore:
    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        self.raw_dir = run_dir / "raw"
        self.raw_dir.mkdir(parents=True, exist_ok=False)
        self.raw_files: list[dict[str, Any]] = []
        self.retrieval_events: list[dict[str, Any]] = []

    def save_raw(
        self,
        source: str,
        label: str,
        request_url: str,
        content: bytes,
        *,
        event_metadata: dict[str, Any] | None = None,
        extension: str = "json",
    ) -> dict[str, Any]:
        digest = sha256_bytes(content)
        directory = self.raw_dir / _safe_label(source)
        directory.mkdir(parents=True, exist_ok=True)
        ext = extension.lstrip(".") or "json"
        name = f"{digest}.{ext}"
        path = directory / name
        if not path.exists():
            path.write_bytes(content)
        item = {
            "source": source,
            "path": path.relative_to(self.run_dir).as_posix(),
            "request_url": request_url,
            "bytes": len(content),
            "sha256": digest,
        }
        if not any(existing["path"] == item["path"] for existing in self.raw_files):
            self.raw_files.append(item)
        event = {**item, "operation": label, **(event_metadata or {})}
        self.retrieval_events.append(event)
        return item

    def write_records(self, records: list[AssertionRecord]) -> str:
        path = self.run_dir / "records.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(record.model_dump_json() + "\n")
        return path.name

    def write_statuses(self, statuses: list[Any]) -> str:
        path = self.run_dir / "statuses.json"
        path.write_text(
            json.dumps([s.model_dump(mode="json") for s in statuses], indent=2) + "\n",
            encoding="utf-8",
        )
        return path.name

    def write_manifest(self, manifest: RunManifest) -> str:
        path = self.run_dir / "manifest.json"
        path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
        return path.name

    def write_json(self, name: str, payload: Any) -> str:
        path = self.run_dir / name
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path.name
