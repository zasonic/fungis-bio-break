"""Hugging Face Hub zero-weight REST API connector for biological models and datasets.

Captures exact Git revision SHAs, LFS weight SHA-256 digests, model card licenses,
gating status, and custom-code execution flags without downloading heavy weight files
or asserting biological ground truth (`taxa=[]`).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

COMMERCIAL_SAFE_HF_LICENSES = frozenset(
    {
        "mit",
        "apache-2.0",
        "bsd-2-clause",
        "bsd-3-clause",
        "bsd",
        "cc-by-4.0",
        "cc-by-3.0",
        "cc-by-sa-4.0",
        "cc-by-sa-3.0",
        "cc0-1.0",
        "isc",
        "unlicense",
    }
)


def normalize_hf_licenses(raw_license: Any, tags: list[str] | None = None) -> list[str]:
    found: list[str] = []
    if isinstance(raw_license, str) and raw_license.strip():
        found.append(raw_license.strip().lower())
    elif isinstance(raw_license, list):
        for item in raw_license:
            if isinstance(item, str) and item.strip():
                found.append(item.strip().lower())
    if not found and tags:
        for tag in tags:
            if isinstance(tag, str) and tag.lower().startswith("license:"):
                val = tag.split(":", 1)[1].strip().lower()
                if val:
                    found.append(val)
    return list(dict.fromkeys(found))


def is_hf_repo_commercial_safe(licenses: list[str], gated: Any) -> bool:
    if gated not in (False, None):
        return False
    if not licenses:
        return False
    return all(lic in COMMERCIAL_SAFE_HF_LICENSES for lic in licenses)


class HuggingFaceHubConnector(BaseConnector):
    source_id = "huggingface-hub"
    api = "https://huggingface.co/api"
    page_cap = 100

    def _normalize_repo(
        self,
        item: dict[str, Any],
        repo_type: str,
        prov: Provenance,
    ) -> AssertionRecord:
        repo_id = item.get("id") or item.get("modelId")
        if not repo_id:
            raise ConnectorError(
                "invalid_response",
                "Hugging Face Hub payload lacks required 'id'; no record was fabricated",
                request_urls=[prov.request_url],
            )
        repo_str = str(repo_id)
        sha = str(item.get("sha") or "").strip()
        tags = [str(t) for t in (item.get("tags") or []) if isinstance(t, str)]
        card_data = item.get("cardData") if isinstance(item.get("cardData"), dict) else {}
        licenses = normalize_hf_licenses(card_data.get("license"), tags)
        gated = item.get("gated", False)
        comm_safe = is_hf_repo_commercial_safe(licenses, gated)

        config = item.get("config") if isinstance(item.get("config"), dict) else {}
        requires_trust_remote_code = ("custom_code" in tags) or bool(config.get("auto_map"))

        siblings = item.get("siblings") if isinstance(item.get("siblings"), list) else []
        files_summary: list[dict[str, Any]] = []
        for sib in siblings[:25]:
            if not isinstance(sib, dict):
                continue
            lfs = sib.get("lfs") if isinstance(sib.get("lfs"), dict) else {}
            files_summary.append(
                {
                    "rfilename": sib.get("rfilename"),
                    "size": lfs.get("size") if lfs.get("size") is not None else sib.get("size"),
                    "blob_id": sib.get("blobId"),
                    "lfs_sha256": lfs.get("sha256"),
                }
            )

        record_suffix = f"{repo_str}@{sha[:12]}" if sha else repo_str
        url_prefix = "https://huggingface.co/datasets" if repo_type == "dataset" else "https://huggingface.co"
        return AssertionRecord(
            record_id=f"huggingface-hub:{repo_type}:{record_suffix}",
            source=self.source_id,
            source_record_id=repo_str,
            record_type="ml_dataset" if repo_type == "dataset" else "ml_model",
            title=f"{repo_str} ({repo_type})",
            source_url=f"{url_prefix}/{repo_str}",
            taxa=[],
            attributes={
                "repo_type": repo_type,
                "repo_id": repo_str,
                "revision_sha": sha or None,
                "last_modified": item.get("lastModified"),
                "pipeline_tag": item.get("pipeline_tag"),
                "library_name": item.get("library_name"),
                "licenses": licenses,
                "gated": gated,
                "private": item.get("private", False),
                "commercial_safe": comm_safe,
                "requires_trust_remote_code": requires_trust_remote_code,
                "downloads": item.get("downloads"),
                "likes": item.get("likes"),
                "tags": tags[:30],
                "file_count": len(siblings),
                "files": files_summary,
            },
            provenance=prov,
        )

    def _parse_identifier(self, raw: str) -> tuple[str, str, str | None]:
        """Return (mode, repo_or_query, optional_revision)."""

        lower = raw.lower()
        if lower.startswith("search:"):
            query = raw[7:].strip()
            if not query:
                raise ConnectorError("invalid_query", "Hugging Face search query cannot be blank")
            return "search", query, None

        repo_type = "model"
        rest = raw
        if lower.startswith("dataset:"):
            repo_type = "dataset"
            rest = raw[8:].strip()
        elif lower.startswith("model:"):
            repo_type = "model"
            rest = raw[6:].strip()
        elif "/" not in raw:
            return "search", raw, None

        revision: str | None = None
        if "@" in rest:
            rest, rev_part = rest.rsplit("@", 1)
            revision = rev_part.strip() or None
        repo_id = rest.strip().strip("/")
        if "/" not in repo_id or len(repo_id.split("/")) != 2:
            raise ConnectorError(
                "invalid_query",
                f"Expected Hugging Face '<owner>/<repo>' identifier, got '{raw}'",
            )
        return repo_type, repo_id, revision

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        raw = identifier.strip()
        if not raw:
            raise ConnectorError("invalid_query", "Hugging Face lookup identifier cannot be blank")

        commercial_only = bool(ctx.options.get("commercial_safe"))
        mode, target, revision = self._parse_identifier(raw)

        if mode == "search":
            page_limit = min(limit, self.page_cap)
            params: dict[str, Any] = {"search": target, "limit": page_limit, "full": "true"}
            payload, prov = self._request_json(
                ctx,
                "GET",
                f"{self.api}/models",
                label="model-search",
                query=params,
                params=params,
            )
            items = payload if isinstance(payload, list) else []
            all_records = [self._normalize_repo(item, "model", prov) for item in items if isinstance(item, dict)]
            if commercial_only:
                records = [r for r in all_records if r.attributes.get("commercial_safe") is True][:limit]
            else:
                records = all_records[:limit]
            return ConnectorResult(
                records=records,
                request_urls=[prov.request_url],
                complete=len(items) < page_limit,
                message=(
                    f"Hugging Face Hub returned {len(records)} model metadata record(s); "
                    "pretrained checkpoints never establish biological ground truth without validation"
                ),
            )

        endpoint_plural = "datasets" if mode == "dataset" else "models"
        owner, name = target.split("/", 1)
        base_path = f"{self.api}/{endpoint_plural}/{quote(owner, safe='')}/{quote(name, safe='')}"
        url = f"{base_path}/revision/{quote(revision, safe='')}" if revision else base_path
        params = {"blobs": "true"}
        payload, prov = self._request_json(
            ctx,
            "GET",
            url,
            label=f"{mode}-metadata",
            query={"repo_type": mode, "repo_id": target, "revision": revision, **params},
            params=params,
        )
        if not isinstance(payload, dict) or not payload:
            return ConnectorResult(
                records=[],
                request_urls=[prov.request_url],
                complete=True,
                message=f"Hugging Face Hub returned no {mode} metadata for {target}",
            )
        record = self._normalize_repo(payload, mode, prov)
        if commercial_only and not record.attributes.get("commercial_safe"):
            raise ConnectorError(
                "rights_restricted",
                (
                    f"Hugging Face {mode} '{target}' is excluded under --commercial-safe "
                    f"(licenses={record.attributes.get('licenses')}, gated={record.attributes.get('gated')})"
                ),
                request_urls=[prov.request_url],
            )
        return ConnectorResult(
            records=[record][:limit],
            request_urls=[prov.request_url],
            complete=True,
            message=(
                f"Hugging Face {mode} '{target}' pinned at revision {record.attributes.get('revision_sha')}; "
                "zero weights downloaded; model predictions require confidence and license review"
            ),
        )
