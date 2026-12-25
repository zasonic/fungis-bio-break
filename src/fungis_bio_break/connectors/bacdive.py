"""BacDive REST v2 exact-taxonomy lookup and bounded full-record retrieval."""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import quote, urlsplit

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, TaxonAssertion

RANK_MARKERS = {"subsp", "subsp.", "subspecies", "ssp", "ssp."}


def _taxon_path(name: str) -> str:
    """Convert a genus[/species[/subspecies]] name to BacDive's path components."""

    tokens = name.split()
    if len(tokens) >= 3 and tokens[2].lower() in RANK_MARKERS:
        del tokens[2]
    if not 1 <= len(tokens) <= 3 or any(not token for token in tokens):
        raise ConnectorError(
            "invalid_request",
            "BacDive taxonomy lookup requires genus, genus species, or genus species subspecies",
        )
    return "/".join(quote(token, safe="") for token in tokens)


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _unique_values(value: Any) -> list[Any]:
    values = value if isinstance(value, list) else [value]
    result: list[Any] = []
    for item in values:
        if item not in result:
            result.append(item)
    return result


def _species_ncbi_taxon_id(general: dict[str, Any]) -> int | None:
    raw = general.get("NCBI tax id")
    entries = raw if isinstance(raw, list) else [raw]
    species_ids = {
        entry.get("NCBI tax id")
        for entry in entries
        if isinstance(entry, dict)
        and str(entry.get("Matching level", "")).casefold() == "species"
        and isinstance(entry.get("NCBI tax id"), int)
        and not isinstance(entry.get("NCBI tax id"), bool)
    }
    return species_ids.copy().pop() if len(species_ids) == 1 else None


def _sequence_accessions(sequence_info: Any) -> list[str]:
    accessions: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                normalized_key = key.casefold()
                if (
                    (normalized_key == "accession" or normalized_key.endswith(" accession"))
                    and isinstance(item, str | int)
                    and str(item) not in accessions
                ):
                    accessions.append(str(item))
                else:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(sequence_info)
    return accessions


class BacDiveConnector(BaseConnector):
    source_id = "bacdive"
    api_base = "https://api.bacdive.dsmz.de/v2"
    api_host = "api.bacdive.dsmz.de"
    page_size = 100

    def _invalid(self, message: str, request_urls: list[str]) -> ConnectorError:
        return ConnectorError(
            "invalid_response", f"BacDive {message}; no record was fabricated", request_urls=request_urls
        )

    def _lookup_page(
        self,
        ctx: CollectionContext,
        url: str,
        name: str,
        path: str,
        limit: int,
        request_urls: list[str],
    ) -> tuple[list[int], int, str | None, dict[str, Any]]:
        query = {"taxon": name, "taxon_path": path, "requested_limit": limit}
        payload, prov = self._request_json(ctx, "GET", url, label="taxon-lookup-v2", query=query)
        request_urls.append(prov.request_url)
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise self._invalid("taxonomy response lacks a results array", request_urls)
        count = payload.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise self._invalid("taxonomy response lacks a non-negative integer count", request_urls)
        ids: list[int] = []
        for item in payload["results"]:
            if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
                raise self._invalid("taxonomy results contain a non-positive or non-integer BacDive ID", request_urls)
            if item not in ids:
                ids.append(item)
        next_url = payload.get("next")
        if next_url is not None:
            if not isinstance(next_url, str):
                raise self._invalid("pagination next value is not a URL or null", request_urls)
            parts = urlsplit(next_url)
            if parts.scheme != "https" or parts.netloc != self.api_host or not parts.path.startswith("/v2/taxon/"):
                raise self._invalid("pagination next URL left the approved REST v2 taxonomy endpoint", request_urls)
        metadata = {
            "reported_match_count": count,
            "next_url": next_url,
            "response_raw_path": prov.raw_path,
            "response_sha256": prov.raw_sha256,
        }
        return ids, count, next_url, metadata

    def _fetch_records(
        self,
        ctx: CollectionContext,
        ids: list[int],
        name: str,
        request_urls: list[str],
    ) -> tuple[dict[int, dict[str, Any]], dict[int, Any]]:
        records: dict[int, dict[str, Any]] = {}
        provenance: dict[int, Any] = {}
        for start in range(0, len(ids), self.page_size):
            chunk = ids[start : start + self.page_size]
            url = f"{self.api_base}/fetch/{';'.join(str(item) for item in chunk)}"
            payload, prov = self._request_json(
                ctx,
                "GET",
                url,
                label="strain-fetch-v2",
                query={"bacdive_ids": chunk, "taxon_query": name},
            )
            request_urls.append(prov.request_url)
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), dict):
                raise self._invalid("fetch response lacks a results object", request_urls)
            for key, record in payload["results"].items():
                if not key.isdigit() or int(key) not in chunk or not isinstance(record, dict):
                    raise self._invalid("fetch results contain an unrequested ID or non-object record", request_urls)
                bacdive_id = int(key)
                general = _dict(record.get("General"))
                native_id = general.get("BacDive-ID")
                if native_id is not None and native_id != bacdive_id:
                    raise self._invalid(f"record {key} has a mismatched General.BacDive-ID", request_urls)
                records[bacdive_id] = record
                provenance[bacdive_id] = prov
        return records, provenance

    def _normalize(
        self,
        bacdive_id: int,
        record: dict[str, Any],
        provenance: Any,
        lookup: dict[str, Any],
    ) -> AssertionRecord:
        general = _dict(record.get("General"))
        taxonomy = _dict(record.get("Name and taxonomic classification"))
        lpsn = _dict(taxonomy.get("LPSN"))
        literature = _dict(record.get("Literature"))
        species = taxonomy.get("species") or lpsn.get("species")
        if not isinstance(species, str) or not species.strip():
            species = None
        designation = taxonomy.get("strain designation")
        title_parts = [value for value in (species, designation) if isinstance(value, str) and value.strip()]
        ncbi_taxon_id = _species_ncbi_taxon_id(general)
        domain = taxonomy.get("domain") or lpsn.get("domain")
        attributes: dict[str, Any] = {
            "bacdive_id": bacdive_id,
            "record": record,
            "lookup": lookup,
            "references": record.get("Reference", []),
        }
        if isinstance(domain, str):
            attributes["domain"] = domain
        for source_key, target_key in (
            ("phylum", "phylum"),
            ("strain designation", "strain_designation"),
            ("type strain", "type_strain"),
        ):
            value = taxonomy.get(source_key)
            if value is not None:
                attributes[target_key] = value
        if "culture collection no." in literature:
            attributes["culture_collection_numbers"] = _unique_values(literature["culture collection no."])
        accessions = _sequence_accessions(record.get("Sequence information"))
        if accessions:
            attributes["sequence_accessions"] = accessions
        if general.get("doi") is not None:
            attributes["record_doi"] = general["doi"]
        taxa = []
        if species:
            taxa.append(
                TaxonAssertion(
                    scientific_name=species,
                    source=self.source_id,
                    rank="species",
                    ncbi_taxon_id=ncbi_taxon_id,
                )
            )
        return AssertionRecord(
            record_id=f"bacdive:{bacdive_id}",
            source=self.source_id,
            source_record_id=str(bacdive_id),
            record_type="microbial_strain",
            title=" ".join(title_parts) if title_parts else f"BacDive strain {bacdive_id}",
            source_url=f"https://bacdive.dsmz.de/strain/{bacdive_id}",
            taxa=taxa,
            attributes=attributes,
            provenance=provenance,
        )

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        path = _taxon_path(name)
        request_urls: list[str] = []
        next_url: str | None = f"{self.api_base}/taxon/{path}"
        ids: list[int] = []
        counts: set[int] = set()
        pages: list[dict[str, Any]] = []
        max_pages = math.ceil(limit / self.page_size)
        while next_url and len(ids) < limit and len(pages) < max_pages:
            page_ids, count, following, metadata = self._lookup_page(ctx, next_url, name, path, limit, request_urls)
            counts.add(count)
            pages.append(metadata)
            for item in page_ids:
                if item not in ids:
                    ids.append(item)
            next_url = following
            if not page_ids and next_url:
                raise self._invalid("pagination returned no IDs alongside a next URL", request_urls)

        reported_count = counts.copy().pop() if len(counts) == 1 else None
        expected = min(limit, reported_count) if reported_count is not None else limit
        selected_ids = ids[:limit]
        lookup_exhausted = next_url is None
        over_return = reported_count is not None and len(ids) > reported_count
        shortfall = len(selected_ids) < expected or (reported_count is not None and len(ids) < expected)
        if not selected_ids:
            complete = reported_count == 0 and lookup_exhausted and not shortfall
            total = reported_count if reported_count is not None else "an unstable number of"
            return ConnectorResult(
                request_urls=request_urls,
                complete=complete,
                message=(
                    f"BacDive returned no normalized strain records from {total} reported taxonomy matches; "
                    "zero matches or an incomplete lookup never establishes biological absence"
                ),
            )

        fetched, provenance = self._fetch_records(ctx, selected_ids, name, request_urls)
        missing_ids = [item for item in selected_ids if item not in fetched]
        complete = not shortfall and not over_return and not missing_ids and len(counts) <= 1
        total = reported_count if reported_count is not None else "changing/unresolved"
        lookup = {
            "taxon_path": path,
            "reported_match_count": reported_count,
            "reported_counts_across_pages": sorted(counts),
            "returned_id_count": len(ids),
            "selected_id_count": len(selected_ids),
            "count_over_return": over_return,
            "pages_fetched": len(pages),
            "page_limit": max_pages,
            "lookup_exhausted": lookup_exhausted,
            "remaining_next_url": next_url,
            "bounded_operation_complete": complete,
            "missing_fetch_ids": missing_ids,
            "lookup_request_urls": request_urls[: len(pages)],
            "pages": pages,
        }
        records = [
            self._normalize(item, fetched[item], provenance[item], lookup)
            for item in selected_ids
            if item in fetched
        ]
        message = (
            f"BacDive normalized {len(records)} of {total} reported strain matches; "
            f"selected {len(selected_ids)} IDs across {len(pages)} lookup page(s). "
            f"bounded_operation_complete={str(complete).lower()}; lookup_exhausted={str(lookup_exhausted).lower()}"
        )
        if missing_ids:
            message += f"; fetch did not return requested IDs {missing_ids}"
        if over_return:
            message += f"; returned ID count {len(ids)} exceeds reported match count {reported_count}"
        if len(counts) > 1:
            message += f"; reported count changed across pages: {sorted(counts)}"
        message += ". Empty sections and unfetched matches are coverage limits, not negative biological findings"
        return ConnectorResult(records=records, request_urls=request_urls, complete=complete, message=message)
