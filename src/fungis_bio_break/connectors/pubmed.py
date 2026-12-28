"""NCBI PubMed E-utilities connector capturing structured XML abstracts, trial IDs, and retraction flags."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from fungis_bio_break.connectors.base import BaseConnector, CollectionContext, ConnectorResult
from fungis_bio_break.errors import ConnectorError
from fungis_bio_break.models import AssertionRecord, Provenance

NCT_INLINE_RE = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)
BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def parse_pubmed_efetch_xml(xml_text: str) -> dict[str, dict[str, Any]]:
    """Parse `<PubmedArticleSet>` XML from `efetch.fcgi` into per-PMID structured abstract & metadata dicts."""

    stripped = xml_text.lstrip()
    if not stripped.startswith("<"):
        return {}
    try:
        root = ET.fromstring(stripped)
    except ET.ParseError:
        return {}

    parsed: dict[str, dict[str, Any]] = {}
    for pub_art in root.findall(".//PubmedArticle"):
        pmid_el = pub_art.find("./MedlineCitation/PMID")
        if pmid_el is None or not (pmid_el.text or "").strip():
            continue
        pmid = (pmid_el.text or "").strip()

        abstract_sections: dict[str, str] = {}
        ordered_chunks: list[str] = []
        for ab_el in pub_art.findall("./MedlineCitation/Article/Abstract/AbstractText"):
            full_text = "".join(ab_el.itertext()).strip()
            if not full_text:
                continue
            label = (ab_el.attrib.get("Label") or ab_el.attrib.get("NlmCategory") or "").strip()
            if label:
                key = label.upper()
                abstract_sections[key] = (
                    f"{abstract_sections[key]} {full_text}".strip() if key in abstract_sections else full_text
                )
                ordered_chunks.append(f"{label}: {full_text}")
            else:
                abstract_sections["ABSTRACT"] = (
                    f"{abstract_sections['ABSTRACT']} {full_text}".strip()
                    if "ABSTRACT" in abstract_sections
                    else full_text
                )
                ordered_chunks.append(full_text)

        full_abstract = "\n".join(ordered_chunks).strip()

        databank_ids: list[str] = []
        acc_xpath = "./MedlineCitation/Article/DataBankList/DataBank/AccessionNumberList/AccessionNumber"
        for acc_el in pub_art.findall(acc_xpath):
            acc_txt = (acc_el.text or "").strip()
            if acc_txt:
                databank_ids.append(acc_txt)

        nct_candidates: list[str] = []
        for acc in databank_ids:
            for m in NCT_INLINE_RE.finditer(acc):
                nct_candidates.append(m.group(1).upper())
        for m in NCT_INLINE_RE.finditer(full_abstract):
            nct_candidates.append(m.group(1).upper())
        referenced_ncts = list(dict.fromkeys(nct_candidates))

        mesh_terms: list[str] = []
        for desc_el in pub_art.findall("./MedlineCitation/MeshHeadingList/MeshHeading/DescriptorName"):
            d_txt = (desc_el.text or "").strip()
            if d_txt:
                mesh_terms.append(d_txt)

        chemicals: list[str] = []
        for chem_el in pub_art.findall("./MedlineCitation/ChemicalList/Chemical/NameOfSubstance"):
            c_txt = (chem_el.text or "").strip()
            if c_txt:
                chemicals.append(c_txt)

        grants: list[str] = []
        for grant_el in pub_art.findall("./MedlineCitation/Article/GrantList/Grant/Agency"):
            g_txt = (grant_el.text or "").strip()
            if g_txt:
                grants.append(g_txt)

        comments_retracted = False
        correction_items: list[str] = []
        for cc_el in pub_art.findall("./MedlineCitation/CommentsCorrectionsList/CommentsCorrections"):
            ref_type = (cc_el.attrib.get("RefType") or "").strip()
            ref_src = "".join(cc_el.itertext()).strip()
            if ref_type:
                if "retractedin" in ref_type.lower() or "retractionof" in ref_type.lower():
                    comments_retracted = True
                correction_items.append(f"{ref_type}: {ref_src}".strip(": "))

        parsed[pmid] = {
            "abstract": full_abstract or None,
            "abstract_sections": abstract_sections,
            "databank_trial_ids": list(dict.fromkeys(databank_ids)),
            "referenced_nct_ids": referenced_ncts,
            "mesh_headings": list(dict.fromkeys(mesh_terms)),
            "chemicals": list(dict.fromkeys(chemicals)),
            "funding_agencies": list(dict.fromkeys(grants)),
            "xml_retracted": comments_retracted,
            "xml_corrections": correction_items,
        }
    return parsed


class PubMedConnector(BaseConnector):
    source_id = "pubmed"

    def _summary_to_record(
        self,
        pmid: str,
        item: dict[str, Any],
        provenance: Provenance,
        xml_detail: dict[str, Any] | None = None,
    ) -> AssertionRecord | None:
        if not isinstance(item, dict) or not item.get("title"):
            return None
        title = str(item.get("title") or "").strip()
        pubtypes = [str(p) for p in (item.get("pubtype") or [])]
        low_types = {p.lower() for p in pubtypes}
        xml_info = xml_detail or {}
        is_retracted = bool(
            {"retracted publication", "retraction of publication"} & low_types
            or "retracted:" in title.lower()
            or xml_info.get("xml_retracted")
        )
        note_parts = [
            p for p in pubtypes if "erratum" in p.lower() or "retract" in p.lower() or "comment" in p.lower()
        ]
        note_parts.extend(str(c) for c in (xml_info.get("xml_corrections") or []))
        correction_notes = "; ".join(dict.fromkeys(note_parts))

        doi: str | None = None
        pmcid: str | None = None
        for aid in item.get("articleids") or []:
            if isinstance(aid, dict):
                idtype = str(aid.get("idtype") or "").lower()
                val = str(aid.get("value") or "").strip()
                if idtype == "doi" and val:
                    doi = val
                elif idtype == "pmc" and val:
                    pmcid = val

        title_ncts = [m.group(1).upper() for m in NCT_INLINE_RE.finditer(title)]
        all_ncts = list(dict.fromkeys([*title_ncts, *(xml_info.get("referenced_nct_ids") or [])]))
        linked_nct = all_ncts[0] if all_ncts else None

        pubdate = str(item.get("epubdate") or item.get("pubdate") or "")
        return AssertionRecord(
            record_id=f"pubmed:{pmid}",
            source=self.source_id,
            source_record_id=pmid,
            record_type="publication",
            title=title,
            source_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            taxa=[],
            attributes={
                "pmid": pmid,
                "pmcid": pmcid,
                "doi": doi,
                "journal": item.get("fulljournalname") or item.get("source"),
                "pub_date": pubdate,
                "public_date": pubdate,
                "publication_types": pubtypes,
                "is_retracted": is_retracted,
                "correction_notes": correction_notes,
                "linked_nct_id": linked_nct,
                "referenced_nct_ids": all_ncts,
                "abstract": xml_info.get("abstract"),
                "abstract_sections": xml_info.get("abstract_sections") or {},
                "databank_trial_ids": xml_info.get("databank_trial_ids") or [],
                "mesh_headings": xml_info.get("mesh_headings") or [],
                "chemicals": xml_info.get("chemicals") or [],
                "funding_agencies": xml_info.get("funding_agencies") or [],
            },
            provenance=provenance,
        )

    def _fetch_abstracts_xml(
        self, pmids: list[str], ctx: CollectionContext
    ) -> tuple[dict[str, dict[str, Any]], Provenance | None, list[str]]:
        xml_params = {"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"}
        try:
            xml_text, xml_prov = self._request_text(
                ctx,
                "GET",
                f"{BASE_URL}/efetch.fcgi",
                label="pubmed-efetch-xml",
                query=xml_params,
                params=xml_params,
                extension="xml",
            )
        except ConnectorError:
            return {}, None, []
        parsed = parse_pubmed_efetch_xml(xml_text)
        return parsed, (xml_prov if parsed else None), [xml_prov.request_url]

    def _fetch_summaries(self, pmids: list[str], ctx: CollectionContext) -> tuple[list[AssertionRecord], list[str]]:
        if not pmids:
            return [], []
        params = {"db": "pubmed", "id": ",".join(pmids), "retmode": "json"}
        payload, prov = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/esummary.fcgi",
            label="pubmed-esummary",
            query=params,
            params=params,
        )
        xml_map, xml_prov, xml_urls = self._fetch_abstracts_xml(pmids, ctx)
        result_map = payload.get("result") if isinstance(payload, dict) else {}
        records: list[AssertionRecord] = []
        if isinstance(result_map, dict):
            for pmid in pmids:
                entry = result_map.get(pmid)
                if isinstance(entry, dict):
                    rec_prov = xml_prov if (xml_prov is not None and pmid in xml_map) else prov
                    rec = self._summary_to_record(pmid, entry, rec_prov, xml_detail=xml_map.get(pmid))
                    if rec is not None:
                        records.append(rec)
        return records, [prov.request_url, *xml_urls]

    def lookup(self, identifier: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = identifier.strip()
        if not clean:
            raise ConnectorError("invalid_query", "pubmed identifier cannot be empty")
        if clean.lower().startswith("pmid:"):
            clean = clean.split(":", 1)[1].strip()
        if clean.isdigit():
            records, urls = self._fetch_summaries([clean], ctx)
            return ConnectorResult(records=records, request_urls=urls, complete=True)
        return self.collect_taxon(clean, limit, ctx)

    def collect_taxon(self, name: str, limit: int, ctx: CollectionContext) -> ConnectorResult:
        clean = name.strip()
        if not clean:
            raise ConnectorError("invalid_query", "pubmed search query cannot be empty")
        cap = max(1, min(limit, 50))
        params = {"db": "pubmed", "term": clean, "retmode": "json", "retmax": str(cap)}
        search_payload, search_prov = self._request_json(
            ctx,
            "GET",
            f"{BASE_URL}/esearch.fcgi",
            label="pubmed-esearch",
            query=params,
            params=params,
        )
        es = search_payload.get("esearchresult") if isinstance(search_payload, dict) else {}
        pmids = [str(i) for i in ((es or {}).get("idlist") or [])][:limit]
        total_raw = (es or {}).get("count")
        total = int(total_raw) if str(total_raw or "").isdigit() else len(pmids)
        records, sum_urls = self._fetch_summaries(pmids, ctx)
        return ConnectorResult(
            records=records,
            request_urls=[search_prov.request_url, *sum_urls],
            complete=len(records) >= total,
        )
