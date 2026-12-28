"""Zero-hardcode RSS 2.0, Atom 1.0, and incremental REST delta crawler.

Discovers new clinical trials, FDA approvals/recalls/CRLs, DailyMed drug labels, and
literature/preprints either from curated zero-auth entries in `registry/feeds.yaml` OR
from arbitrary ad-hoc URLs (`--url`) and topic windows (`--topic`, `--since`), with:
- Persistent HTTP conditional-fetch checkpoints (`ETag`, `Last-Modified`, `seen_ids`, `last_cursor`),
- Immutable `RunStore` raw XML/JSON byte capture + SHA-256 verification (`fbb verify` compatible),
- Automatic companion `variables_schema.txt` generation, and
- Optional direct ingestion into `PharmaWarehouse` with deterministic drug resolution.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml
from pydantic import Field, TypeAdapter

from fungis_bio_break import __version__
from fungis_bio_break.connectors.base import CollectionContext, sanitize_url
from fungis_bio_break.connectors.clinicaltrials_gov import ClinicalTrialsGovConnector
from fungis_bio_break.connectors.fda_crl import FDACRLArchiveConnector
from fungis_bio_break.models import AssertionRecord, Provenance, RunManifest, SourceStatus, StrictModel, utc_now
from fungis_bio_break.registry import get_source, load_sources
from fungis_bio_break.runner import new_run_id
from fungis_bio_break.schema_manifest import DEFAULT_MANIFEST_FILENAME, write_run_variables_manifest
from fungis_bio_break.storage import RunStore

FeedProtocol = Literal[
    "rss_atom",
    "ctgov_delta_api",
    "openfda_crl_delta_api",
    "europe_pmc_delta_api",
    "pubmed_edat_delta_api",
]

NCT_INLINE_RE = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)
FDA_APP_RE = re.compile(r"\b((?:NDA|BLA|ANDA)\s*\d{4,7})\b", re.IGNORECASE)
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.IGNORECASE)
SETID_RE = re.compile(
    r"setid=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
    re.IGNORECASE,
)
HTML_TAG_RE = re.compile(r"<[^>]+>")


class FeedSpec(StrictModel):
    id: str
    source_id: str
    title: str
    protocol: FeedProtocol
    feed_url: str
    default_params: dict[str, str] = Field(default_factory=dict)
    topic_category: str
    organism_groups: list[str] = Field(default_factory=list)
    license: str
    license_verified: bool = True
    notes: str = ""


class FeedCrawlStatus(StrictModel):
    feed_id: str
    source_id: str
    protocol: FeedProtocol
    request_url: str
    status: Literal["success", "not_modified", "empty", "error"]
    fetched_items: int = 0
    new_items: int = 0
    skipped_seen: int = 0
    http_status: int | None = None
    next_cursor: str | None = None
    message: str | None = None


class FeedCrawlReport(StrictModel):
    schema_version: str = "0.1.0"
    tool_version: str = __version__
    run_id: str
    run_dir: str
    checkpoint_file: str
    started_at: datetime
    completed_at: datetime
    total_new_records: int
    total_skipped_seen: int
    warehouse_ingested_records: int = 0
    statuses: list[FeedCrawlStatus] = Field(default_factory=list)


def feeds_path() -> Path:
    try:
        return Path(str(files("fungis_bio_break").joinpath("data/feeds.yaml")))
    except (TypeError, FileNotFoundError):
        return Path(__file__).resolve().parents[2] / "registry" / "feeds.yaml"


@lru_cache(maxsize=1)
def load_feeds() -> dict[str, FeedSpec]:
    path = feeds_path()
    if not path.exists():
        path = Path(__file__).resolve().parents[2] / "registry" / "feeds.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    specs = TypeAdapter(list[FeedSpec]).validate_python(payload["feeds"])
    known_sources = load_sources()
    result: dict[str, FeedSpec] = {}
    for spec in specs:
        if spec.id in result:
            raise ValueError(f"Duplicate feed id '{spec.id}'")
        if spec.source_id not in known_sources:
            raise ValueError(f"Feed '{spec.id}' references unknown source_id '{spec.source_id}'")
        result[spec.id] = spec
    return result


def get_feed(feed_id: str) -> FeedSpec:
    feeds = load_feeds()
    try:
        return feeds[feed_id]
    except KeyError as exc:
        choices = ", ".join(sorted(feeds))
        raise ValueError(f"Unknown feed '{feed_id}'. Choose from: {choices}") from exc


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(HTML_TAG_RE.sub(" ", raw))).strip()


def _parse_feed_date(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    try:
        dt = parsedate_to_datetime(text)
        return dt.date().isoformat()
    except (TypeError, ValueError):
        pass
    iso_match = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if iso_match:
        return iso_match.group(1)
    return None


def _extract_embedded_ids(text: str) -> dict[str, list[str]]:
    ncts = list(dict.fromkeys(m.group(1).upper() for m in NCT_INLINE_RE.finditer(text)))
    apps = list(dict.fromkeys(re.sub(r"\s+", "", m.group(1)).upper() for m in FDA_APP_RE.finditer(text)))
    dois = list(dict.fromkeys(m.group(1).rstrip(".,;)") for m in DOI_RE.finditer(text)))
    setids = list(dict.fromkeys(m.group(1).lower() for m in SETID_RE.finditer(text)))
    return {
        "referenced_nct_ids": ncts,
        "fda_application_numbers": apps,
        "referenced_dois": dois,
        "dailymed_setids": setids,
    }


def parse_rss_or_atom_xml(
    xml_text: str,
    *,
    source_id: str,
    feed_id: str,
    provenance: Provenance,
    limit: int = 50,
) -> list[AssertionRecord]:
    """Parse RSS 2.0 `<item>` or Atom 1.0 `<entry>` feeds into provenance-tracked AssertionRecords."""

    stripped = xml_text.lstrip()
    if not stripped.startswith("<"):
        return []
    try:
        root = ET.fromstring(stripped)
    except ET.ParseError:
        return []

    records: list[AssertionRecord] = []
    rss_items = root.findall("./channel/item")
    dc_date_tag = "{http://purl.org/dc/elements/1.1/}date"

    if rss_items:
        for item in rss_items[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip() or None
            guid = (item.findtext("guid") or link or title).strip()
            desc_raw = item.findtext("description") or ""
            summary = _strip_html(desc_raw)[:2500]
            pub_raw = item.findtext("pubDate") or item.findtext(dc_date_tag)
            pub_iso = _parse_feed_date(pub_raw)
            cats = [(c.text or "").strip() for c in item.findall("category") if (c.text or "").strip()]
            combined = f"{title} {link or ''} {summary}"
            ext_ids = _extract_embedded_ids(combined)
            rec_key = hashlib.sha256(f"{feed_id}:{guid}".encode()).hexdigest()[:16]
            ext_id = guid if re.fullmatch(r"[A-Za-z0-9:._-]{2,64}", guid) else rec_key
            records.append(
                AssertionRecord(
                    record_id=f"{source_id}:feed:{feed_id}:{ext_id}",
                    source=source_id,
                    source_record_id=ext_id,
                    record_type="feed_item",
                    title=title or ext_id,
                    source_url=link,
                    taxa=[],
                    attributes={
                        "feed_id": feed_id,
                        "feed_protocol": "rss_2.0",
                        "guid": guid,
                        "summary": summary,
                        "categories": cats,
                        "pub_date_raw": pub_raw,
                        "public_date": pub_iso,
                        **ext_ids,
                    },
                    provenance=provenance,
                )
            )
        return records

    atom_ns = "{http://www.w3.org/2005/Atom}"
    atom_entries = root.findall(f"{atom_ns}entry") or root.findall("entry")
    for entry in atom_entries[:limit]:
        title = (entry.findtext(f"{atom_ns}title") or entry.findtext("title") or "").strip()
        entry_id = (entry.findtext(f"{atom_ns}id") or entry.findtext("id") or title).strip()
        link_el = entry.find(f"{atom_ns}link")
        if link_el is None:
            link_el = entry.find("link")
        link = link_el.attrib.get("href") if link_el is not None else None
        summary_raw = (
            entry.findtext(f"{atom_ns}summary")
            or entry.findtext(f"{atom_ns}content")
            or entry.findtext("summary")
            or ""
        )
        summary = _strip_html(summary_raw)[:2500]
        pub_raw = (
            entry.findtext(f"{atom_ns}updated")
            or entry.findtext(f"{atom_ns}published")
            or entry.findtext("updated")
        )
        pub_iso = _parse_feed_date(pub_raw)
        cats = [
            c.attrib.get("term", "").strip()
            for c in [*entry.findall(f"{atom_ns}category"), *entry.findall("category")]
            if c.attrib.get("term", "").strip()
        ]
        ext_ids = _extract_embedded_ids(f"{title} {link or ''} {summary}")
        rec_key = hashlib.sha256(f"{feed_id}:{entry_id}".encode()).hexdigest()[:16]
        ext_id = entry_id if re.fullmatch(r"[A-Za-z0-9:._-]{2,64}", entry_id) else rec_key
        records.append(
            AssertionRecord(
                record_id=f"{source_id}:feed:{feed_id}:{ext_id}",
                source=source_id,
                source_record_id=ext_id,
                record_type="feed_item",
                title=title or ext_id,
                source_url=link,
                taxa=[],
                attributes={
                    "feed_id": feed_id,
                    "feed_protocol": "atom_1.0",
                    "guid": entry_id,
                    "summary": summary,
                    "categories": cats,
                    "pub_date_raw": pub_raw,
                    "public_date": pub_iso,
                    **ext_ids,
                },
                provenance=provenance,
            )
        )
    return records


def _load_checkpoints(path: Path, *, reset: bool) -> dict[str, Any]:
    if reset or not path.exists():
        return {"feeds": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("feeds"), dict):
            return data
    except json.JSONDecodeError:
        pass
    return {"feeds": {}}


def _save_checkpoints(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def crawl_feeds(
    feed_ids: list[str] | None = None,
    *,
    all_feeds: bool = False,
    custom_urls: list[str] | None = None,
    topic: str | None = None,
    since: date | None = None,
    limit: int = 25,
    checkpoint_file: Path = Path("runs/feeds/feed_checkpoints.json"),
    reset_checkpoint: bool = False,
    output_root: Path = Path("runs/feeds"),
    commercial_safe: bool = False,
    warehouse: Any | None = None,
    client: httpx.Client | None = None,
) -> tuple[Path, FeedCrawlReport]:
    """Incrementally crawl configured feeds, ad-hoc RSS/Atom URLs, or dynamic topic delta APIs."""

    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    catalog = load_feeds()
    targets: list[FeedSpec] = []
    if all_feeds:
        targets.extend(catalog.values())
    elif feed_ids:
        targets.extend(get_feed(fid) for fid in feed_ids)

    for idx, url in enumerate(custom_urls or [], start=1):
        clean_url = url.strip()
        if not clean_url:
            continue
        url_hash = hashlib.sha256(clean_url.encode("utf-8")).hexdigest()[:8]
        targets.append(
            FeedSpec(
                id=f"custom-rss-{idx}-{url_hash}",
                source_id="clinicaltrials-gov" if "clinicaltrials.gov" in clean_url else "openfda",
                title=f"Ad-hoc RSS/Atom Feed ({clean_url[:60]})",
                protocol="rss_atom",
                feed_url=clean_url,
                topic_category="ad_hoc_feed",
                license="Inspect upstream feed terms before redistribution",
                license_verified=False,
            )
        )

    if not targets:
        if topic:
            # Zero-hardcode dynamic topic mode: query CT.gov v2 delta + Europe PMC delta directly
            targets.extend([catalog["ctgov-delta-api"], catalog["europe-pmc-microbial-pharma-delta"]])
        else:
            raise ValueError("Specify feed IDs, --all, --url <RSS/Atom URL>, or --topic <query>.")

    checkpoints = _load_checkpoints(checkpoint_file, reset=reset_checkpoint)
    feed_state_map: dict[str, Any] = checkpoints.setdefault("feeds", {})

    started_at = utc_now()
    run_id = f"feeds-{new_run_id()}"
    store = RunStore(output_root / run_id)

    all_records: list[AssertionRecord] = []
    source_status_buckets: dict[str, dict[str, Any]] = {}
    feed_statuses: list[FeedCrawlStatus] = []
    total_skipped = 0

    owns_client = client is None
    http = client or httpx.Client(
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True,
        headers={
            "User-Agent": (
                f"FungisBioBreak/{__version__} (+https://github.com/zasonic/fungis-bio-break; incremental feed crawler)"
            )
        },
    )
    try:
        for spec in targets:
            if commercial_safe:
                from fungis_bio_break.rights import supports_commercial_safe_execution

                src_spec = get_source(spec.source_id)
                ok, reason = supports_commercial_safe_execution(src_spec)
                if not ok:
                    feed_statuses.append(
                        FeedCrawlStatus(
                            feed_id=spec.id,
                            source_id=spec.source_id,
                            protocol=spec.protocol,
                            request_url=sanitize_url(spec.feed_url),
                            status="error",
                            message=f"Excluded by --commercial-safe: {reason}",
                        )
                    )
                    continue

            prev = feed_state_map.get(spec.id) or {}
            seen_ids: set[str] = set(prev.get("seen_ids") or [])
            req_headers: dict[str, str] = {}
            if not reset_checkpoint and spec.protocol == "rss_atom":
                if prev.get("etag"):
                    req_headers["If-None-Match"] = str(prev["etag"])
                if prev.get("last_modified"):
                    req_headers["If-Modified-Since"] = str(prev["last_modified"])

            src_obj = get_source(spec.source_id)
            ctx = CollectionContext(client=http, store=store, source=src_obj, options={})
            bucket = source_status_buckets.setdefault(
                spec.source_id,
                {"count": 0, "urls": [], "errors": [], "messages": []},
            )

            try:
                fetched_recs: list[AssertionRecord] = []
                next_cursor: str | None = None
                req_url = sanitize_url(spec.feed_url)
                http_code: int | None = None
                etag: str | None = prev.get("etag")
                last_mod: str | None = prev.get("last_modified")

                if spec.protocol == "rss_atom":
                    accept_val = "application/rss+xml, application/atom+xml, application/xml, text/xml"
                    resp = http.get(
                        spec.feed_url,
                        headers={"Accept": accept_val, **req_headers},
                    )
                    http_code = resp.status_code
                    req_url = sanitize_url(str(resp.request.url))
                    if http_code == 304:
                        feed_statuses.append(
                            FeedCrawlStatus(
                                feed_id=spec.id,
                                source_id=spec.source_id,
                                protocol=spec.protocol,
                                request_url=req_url,
                                status="not_modified",
                                http_status=304,
                                message="HTTP 304 Not Modified (checkpoint ETag/Last-Modified matched)",
                            )
                        )
                        continue
                    resp.raise_for_status()
                    etag = resp.headers.get("ETag") or etag
                    last_mod = resp.headers.get("Last-Modified") or last_mod
                    xml_text, prov = ctx.capture_text(
                        resp,
                        label=f"feed-{spec.id}",
                        query={"feed_id": spec.id, "protocol": "rss_atom"},
                        extension="xml",
                    )
                    fetched_recs = parse_rss_or_atom_xml(
                        xml_text,
                        source_id=spec.source_id,
                        feed_id=spec.id,
                        provenance=prov,
                        limit=limit,
                    )

                elif spec.protocol == "ctgov_delta_api":
                    q_term = topic or spec.default_params.get("query.term") or "antifungal"
                    since_iso = (since or date(2026, 1, 1)).isoformat()
                    params: dict[str, str] = {
                        "query.term": q_term,
                        "filter.advanced": f"AREA[LastUpdatePostDate]RANGE[{since_iso},MAX]",
                        "pageSize": str(min(limit, 50)),
                        "countTotal": "true",
                    }
                    if not reset_checkpoint and prev.get("next_cursor") and not topic:
                        params["pageToken"] = str(prev["next_cursor"])
                    resp = http.get(spec.feed_url, params=params, headers={"Accept": "application/json"})
                    http_code = resp.status_code
                    req_url = sanitize_url(str(resp.request.url))
                    resp.raise_for_status()
                    payload, prov = ctx.capture_json(resp, label=f"feed-{spec.id}", query=params)
                    ct_conn = ClinicalTrialsGovConnector()
                    for study in (payload.get("studies") or [])[:limit]:
                        if isinstance(study, dict):
                            rec = ct_conn._study_to_record(study, prov)
                            if rec is not None:
                                fetched_recs.append(rec)
                    next_cursor = payload.get("nextPageToken")

                elif spec.protocol == "openfda_crl_delta_api":
                    default_search = spec.default_params.get("search") or 'letter_type:"COMPLETE RESPONSE"'
                    search_expr = f'text:"{topic}"' if topic else default_search
                    params = {"search": search_expr, "limit": str(min(limit, 25))}
                    resp = http.get(spec.feed_url, params=params, headers={"Accept": "application/json"})
                    http_code = resp.status_code
                    req_url = sanitize_url(str(resp.request.url))
                    if http_code == 404:
                        ctx.capture_json(resp, label=f"feed-{spec.id}-empty", query=params)
                    else:
                        resp.raise_for_status()
                        payload, prov = ctx.capture_json(resp, label=f"feed-{spec.id}", query=params)
                        crl_conn = FDACRLArchiveConnector()
                        for item in (payload.get("results") or [])[:limit]:
                            if isinstance(item, dict):
                                fetched_recs.append(crl_conn._item_to_record(item, prov))

                elif spec.protocol == "europe_pmc_delta_api":
                    base_q = topic or spec.default_params.get("query") or "antifungal"
                    since_iso = (since or date(2026, 1, 1)).isoformat()
                    until_iso = date.today().isoformat()
                    full_q = f"({base_q}) AND FIRST_PDATE:[{since_iso} TO {until_iso}]"
                    params = {
                        "query": full_q,
                        "format": "json",
                        "pageSize": str(min(limit, 25)),
                        "cursorMark": (
                            str(prev["next_cursor"])
                            if (not reset_checkpoint and prev.get("next_cursor") and not topic)
                            else "*"
                        ),
                    }
                    resp = http.get(spec.feed_url, params=params, headers={"Accept": "application/json"})
                    http_code = resp.status_code
                    req_url = sanitize_url(str(resp.request.url))
                    resp.raise_for_status()
                    payload, prov = ctx.capture_json(resp, label=f"feed-{spec.id}", query=params)
                    next_cursor = payload.get("nextCursorMark")
                    for item in ((payload.get("resultList") or {}).get("result") or [])[:limit]:
                        if not isinstance(item, dict):
                            continue
                        ext_id = str(item.get("id") or item.get("pmid") or item.get("doi") or "unknown")
                        title = str(item.get("title") or ext_id)
                        doi = item.get("doi")
                        pmid = item.get("pmid")
                        src_url = (
                            f"https://doi.org/{doi}"
                            if doi
                            else f"https://europepmc.org/article/MED/{pmid or ext_id}"
                        )
                        fetched_recs.append(
                            AssertionRecord(
                                record_id=f"europe-pmc:{ext_id}",
                                source="europe-pmc",
                                source_record_id=ext_id,
                                record_type="publication",
                                title=title,
                                source_url=src_url,
                                taxa=[],
                                attributes={
                                    "pmid": pmid,
                                    "pmcid": item.get("pmcid"),
                                    "doi": doi,
                                    "journal": item.get("journalTitle"),
                                    "pub_date": item.get("firstPublicationDate"),
                                    "public_date": item.get("firstPublicationDate"),
                                    "source_subdb": item.get("source"),
                                    "abstract": item.get("abstractText"),
                                },
                                provenance=prov,
                            )
                        )

                new_recs: list[AssertionRecord] = []
                skipped = 0
                for rec in fetched_recs:
                    if rec.record_id in seen_ids:
                        skipped += 1
                        continue
                    seen_ids.add(rec.record_id)
                    new_recs.append(rec)

                all_records.extend(new_recs)
                total_skipped += skipped
                bucket["count"] += len(new_recs)
                bucket["urls"].append(req_url)

                feed_state_map[spec.id] = {
                    "last_crawled_at": datetime.now(UTC).isoformat(),
                    "etag": etag,
                    "last_modified": last_mod,
                    "next_cursor": next_cursor,
                    "seen_ids": sorted(seen_ids)[-5000:],
                }
                feed_statuses.append(
                    FeedCrawlStatus(
                        feed_id=spec.id,
                        source_id=spec.source_id,
                        protocol=spec.protocol,
                        request_url=req_url,
                        status="success" if new_recs else "empty",
                        fetched_items=len(fetched_recs),
                        new_items=len(new_recs),
                        skipped_seen=skipped,
                        http_status=http_code,
                        next_cursor=next_cursor,
                    )
                )
            except Exception as exc:
                bucket["errors"].append(f"{type(exc).__name__}: {exc}")
                feed_statuses.append(
                    FeedCrawlStatus(
                        feed_id=spec.id,
                        source_id=spec.source_id,
                        protocol=spec.protocol,
                        request_url=sanitize_url(spec.feed_url),
                        status="error",
                        message=f"{type(exc).__name__}: {exc}",
                    )
                )
    finally:
        if owns_client:
            http.close()

    # Deduplicate records by record_id if overlapping feeds emitted the same record
    deduped_map: dict[str, AssertionRecord] = {}
    for rec in all_records:
        deduped_map[rec.record_id] = rec
    deduped_records = list(deduped_map.values())

    counts_actual: dict[str, int] = {}
    for rec in deduped_records:
        counts_actual[rec.source] = counts_actual.get(rec.source, 0) + 1

    statuses: list[SourceStatus] = []
    for sid, b in sorted(source_status_buckets.items()):
        cnt = counts_actual.get(sid, 0)
        has_err = bool(b["errors"]) and cnt == 0
        statuses.append(
            SourceStatus(
                source=sid,
                status="error" if has_err else ("success" if cnt > 0 else "empty"),
                complete=not bool(b["errors"]),
                query={"command": "feeds_crawl", "topic": topic, "since": since.isoformat() if since else None},
                record_count=cnt,
                request_urls=b["urls"],
                error_code="request_failed" if has_err else None,
                message="; ".join(b["errors"]) if b["errors"] else None,
            )
        )

    rec_file = store.write_records(deduped_records)
    st_file = store.write_statuses(statuses)
    completed_at = utc_now()
    manifest = RunManifest(
        run_id=run_id,
        tool_version=__version__,
        command=f"feeds crawl ({len(targets)} feed(s))",
        query={
            "feed_ids": [t.id for t in targets],
            "topic": topic,
            "since": since.isoformat() if since else None,
            "limit": limit,
        },
        started_at=started_at,
        completed_at=completed_at,
        record_count=len(deduped_records),
        statuses=statuses,
        raw_files=store.raw_files,
        retrieval_events=store.retrieval_events,
        output_files=[rec_file, st_file, DEFAULT_MANIFEST_FILENAME, "manifest.json"],
        limitations=[
            "Incremental feed items are bounded snapshots captured at crawl time.",
            "RSS/Atom summaries never assert taxa or biological origin (taxa=[]).",
            "Upstream feed terms and publisher copyright apply to abstract/description text.",
        ],
    )
    store.write_manifest(manifest)
    write_run_variables_manifest(store.run_dir, manifest=manifest, records=deduped_records)
    _save_checkpoints(checkpoint_file, checkpoints)

    ingested_count = 0
    if warehouse is not None and deduped_records:
        from fungis_bio_break.pharma.resolution import PharmaceuticalEntityResolver

        resolver = PharmaceuticalEntityResolver()
        by_drug: dict[str, tuple[Any, list[AssertionRecord]]] = {}
        for rec in deduped_records:
            if rec.source in {"clinicaltrials-gov", "fda-crl-archive", "europe-pmc", "pubmed"}:
                if rec.record_type == "feed_item":
                    continue
                intrs = rec.attributes.get("interventions") or []
                first_name = (
                    intrs[0].get("name")
                    if (intrs and isinstance(intrs[0], dict) and intrs[0].get("name"))
                    else (rec.attributes.get("application_number") or rec.title or rec.source_record_id)
                )
                d_obj, _ = resolver.resolve_drug(str(first_name)[:80])
                by_drug.setdefault(d_obj.drug_id, (d_obj, []))[1].append(rec)
        for d_obj, d_recs in by_drug.values():
            warehouse.upsert_drug(d_obj)
            warehouse.ingest_assertion_records(d_recs, drug_id=d_obj.drug_id)
            ingested_count += len(d_recs)

    report = FeedCrawlReport(
        run_id=run_id,
        run_dir=str(store.run_dir),
        checkpoint_file=str(checkpoint_file),
        started_at=started_at,
        completed_at=completed_at,
        total_new_records=len(deduped_records),
        total_skipped_seen=total_skipped,
        warehouse_ingested_records=ingested_count,
        statuses=feed_statuses,
    )
    return store.run_dir, report
