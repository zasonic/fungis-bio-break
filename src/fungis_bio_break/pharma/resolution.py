"""Deterministic-before-fuzzy pharmaceutical entity & study-family resolution (Sections 9 & 10).

Resolves generic names, brand names, development codes (`SER-109` <-> `Vowst`), RxCUIs,
ChEMBL IDs, InChIKeys, NCT numbers, PMIDs, DOIs, and FDA application numbers while
preserving ambiguous matches in a review queue and refusing to collapse distinct salts,
formulations, or treatment arms.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, TypeAdapter

from fungis_bio_break.models import AssertionRecord, StrictModel
from fungis_bio_break.pharma.models import BiosyntheticLineage, CanonicalDrug, MicrobialOrigin

NCT_RE = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)
SALT_AND_ROUTE_TOKENS = frozenset(
    {
        "iv",
        "oral",
        "topical",
        "ophthalmic",
        "liposomal",
        "extended-release",
        "immediate-release",
        "microemulsion",
        "nanoparticles",
    }
)


class BenchmarkProgramSpec(StrictModel):
    drug_id: str
    canonical_name: str
    rxcui: str | None = None
    chembl_id: str | None = None
    pubchem_cid: str | None = None
    chebi_id: str | None = None
    inchikey: str | None = None
    unii: str | None = None
    generic_names: list[str] = Field(default_factory=list)
    brand_names: list[str] = Field(default_factory=list)
    development_codes: list[str] = Field(default_factory=list)
    fda_application_numbers: list[str] = Field(default_factory=list)
    distinct_formulations: list[str] = Field(default_factory=list)
    primary_indication: str
    development_stage: str
    microbial_origins: list[MicrobialOrigin] = Field(default_factory=list)
    biosynthetic_lineages: list[BiosyntheticLineage] = Field(default_factory=list)

    def to_canonical_drug(
        self,
        *,
        method: Literal["deterministic_id", "curated_alias", "fuzzy_reviewed"] = "deterministic_id",
        confidence: float = 1.0,
    ) -> CanonicalDrug:
        return CanonicalDrug(
            drug_id=self.drug_id,
            canonical_name=self.canonical_name,
            rxcui=self.rxcui,
            chembl_id=self.chembl_id,
            pubchem_cid=self.pubchem_cid,
            chebi_id=self.chebi_id,
            inchikey=self.inchikey,
            unii=self.unii,
            generic_names=self.generic_names,
            brand_names=self.brand_names,
            development_codes=self.development_codes,
            fda_application_numbers=self.fda_application_numbers,
            distinct_formulations=self.distinct_formulations,
            microbial_origins=self.microbial_origins,
            biosynthetic_lineages=self.biosynthetic_lineages,
            resolution_method=method,
            resolution_confidence=confidence,
        )


class AmbiguousEntityMatch(StrictModel):
    query_text: str
    candidate_drug_id: str
    candidate_name: str
    similarity_score: float
    reason: str
    requires_human_review: bool = True


class StudyFamily(StrictModel):
    """Groups multiple publications and registry snapshots describing one underlying study."""

    study_family_id: str
    nct_id: str | None = None
    canonical_title: str
    member_record_ids: list[str]
    primary_trial_record_id: str | None = None
    publication_record_ids: list[str] = Field(default_factory=list)


def benchmark_registry_path() -> Path:
    try:
        return Path(str(files("fungis_bio_break").joinpath("data/pharma_benchmark.yaml")))
    except (TypeError, FileNotFoundError):
        return Path(__file__).resolve().parents[3] / "registry" / "pharma_benchmark.yaml"


@lru_cache(maxsize=1)
def load_benchmark_programs() -> dict[str, BenchmarkProgramSpec]:
    path = benchmark_registry_path()
    if not path.exists():
        path = Path(__file__).resolve().parents[3] / "registry" / "pharma_benchmark.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    specs = TypeAdapter(list[BenchmarkProgramSpec]).validate_python(payload["programs"])
    return {spec.drug_id: spec for spec in specs}


def _norm_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.strip().lower())


def _string_similarity(a: str, b: str) -> float:
    try:
        from rapidfuzz import fuzz  # type: ignore[import-not-found]

        return float(fuzz.token_sort_ratio(a.lower(), b.lower())) / 100.0
    except ImportError:
        return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _conflicts_on_formulation_or_route(query: str, candidate: str) -> bool:
    q_toks = set(re.findall(r"[a-z0-9\-]+", query.lower())) & SALT_AND_ROUTE_TOKENS
    c_toks = set(re.findall(r"[a-z0-9\-]+", candidate.lower())) & SALT_AND_ROUTE_TOKENS
    return bool(q_toks and c_toks and q_toks != c_toks)


class PharmaceuticalEntityResolver:
    """Deterministic-first resolver across authority IDs, dev codes, brands, and generics."""

    def __init__(self, extra_drugs: list[CanonicalDrug] | None = None) -> None:
        self._catalog: dict[str, CanonicalDrug] = {
            spec.drug_id: spec.to_canonical_drug() for spec in load_benchmark_programs().values()
        }
        for drug in extra_drugs or []:
            self._catalog[drug.drug_id] = drug
        self.ambiguous_queue: list[AmbiguousEntityMatch] = []

    def resolve_drug(
        self,
        query: str,
        *,
        rxcui: str | None = None,
        chembl_id: str | None = None,
        inchikey: str | None = None,
        fda_app: str | None = None,
    ) -> tuple[CanonicalDrug, list[AmbiguousEntityMatch]]:
        """Resolve a drug string or identifier deterministically before approximate matching."""

        clean = query.strip()
        if not clean and not any([rxcui, chembl_id, inchikey, fda_app]):
            raise ValueError("Cannot resolve empty pharmaceutical query")

        # 1. Deterministic authority identifier matching (InChIKey connectivity, RxCUI, ChEMBL, NDA/BLA)
        ik_conn = inchikey.strip().upper()[:14] if inchikey and len(inchikey.strip()) >= 14 else None
        for drug in self._catalog.values():
            if ik_conn and drug.inchikey and drug.inchikey.upper()[:14] == ik_conn:
                return drug.model_copy(
                    update={"resolution_method": "deterministic_id", "resolution_confidence": 1.0}
                ), []
            if rxcui and drug.rxcui and drug.rxcui == rxcui.strip():
                return drug.model_copy(
                    update={"resolution_method": "deterministic_id", "resolution_confidence": 1.0}
                ), []
            if chembl_id and drug.chembl_id and drug.chembl_id.upper() == chembl_id.strip().upper():
                return drug.model_copy(
                    update={"resolution_method": "deterministic_id", "resolution_confidence": 1.0}
                ), []
            if fda_app and any(a.upper() == fda_app.strip().upper() for a in drug.fda_application_numbers):
                return drug.model_copy(
                    update={"resolution_method": "deterministic_id", "resolution_confidence": 1.0}
                ), []

        # Also check if query itself is drug_id, RxCUI, ChEMBL ID, or NDA/BLA
        norm_q = _norm_token(clean)
        if clean in self._catalog:
            return self._catalog[clean], []
        for drug in self._catalog.values():
            det_ids = [
                drug.drug_id,
                drug.rxcui or "",
                drug.chembl_id or "",
                drug.chebi_id or "",
                drug.inchikey or "",
                *drug.fda_application_numbers,
            ]
            if any(d and _norm_token(d) == norm_q for d in det_ids):
                return drug.model_copy(
                    update={"resolution_method": "deterministic_id", "resolution_confidence": 1.0}
                ), []

        # 2. Exact normalized alias / brand / development-code lookup
        for drug in self._catalog.values():
            aliases = [
                drug.canonical_name,
                *drug.generic_names,
                *drug.brand_names,
                *drug.development_codes,
            ]
            if any(_norm_token(a) == norm_q for a in aliases if a):
                return drug.model_copy(update={"resolution_method": "curated_alias", "resolution_confidence": 0.99}), []

        # 3. Approximate lexical matching with strict formulation guard and ambiguity queue
        scored: list[tuple[float, CanonicalDrug, str]] = []
        for drug in self._catalog.values():
            for label in [drug.canonical_name, *drug.generic_names, *drug.brand_names, *drug.development_codes]:
                if not label:
                    continue
                if _conflicts_on_formulation_or_route(clean, label):
                    continue
                sim = _string_similarity(clean, label)
                if sim >= 0.78:
                    scored.append((sim, drug, label))

        scored.sort(key=lambda item: item[0], reverse=True)
        ambiguous: list[AmbiguousEntityMatch] = []
        if scored:
            top_sim, top_drug, top_label = scored[0]
            runner_up_distinct = next((s for s in scored[1:] if s[1].drug_id != top_drug.drug_id), None)
            if top_sim >= 0.93 and (runner_up_distinct is None or top_sim - runner_up_distinct[0] >= 0.08):
                return (
                    top_drug.model_copy(
                        update={"resolution_method": "fuzzy_reviewed", "resolution_confidence": round(top_sim, 4)}
                    ),
                    [],
                )
            seen_ids: set[str] = set()
            for sim, cand_drug, cand_lbl in scored:
                if cand_drug.drug_id in seen_ids:
                    continue
                seen_ids.add(cand_drug.drug_id)
                match = AmbiguousEntityMatch(
                    query_text=clean,
                    candidate_drug_id=cand_drug.drug_id,
                    candidate_name=f"{cand_drug.canonical_name} (matched '{cand_lbl}')",
                    similarity_score=round(sim, 4),
                    reason="Approximate similarity below deterministic auto-merge threshold (0.93) or close runner-up.",
                )
                ambiguous.append(match)
                self.ambiguous_queue.append(match)

        # Unregistered novel query: mint deterministic provisional identity without false merging
        slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-") or "unknown"
        provisional = CanonicalDrug(
            drug_id=f"drug:{slug}",
            canonical_name=clean,
            rxcui=rxcui,
            chembl_id=chembl_id,
            inchikey=inchikey,
            generic_names=[clean.lower()],
            fda_application_numbers=[fda_app] if fda_app else [],
            resolution_method="curated_alias",
            resolution_confidence=0.5 if ambiguous else 0.85,
        )
        return provisional, ambiguous


def deduplicate_study_families(records: list[AssertionRecord]) -> list[StudyFamily]:
    """Prevent multiple publications describing the same NCT clinical trial from double-counting."""

    by_nct: dict[str, list[AssertionRecord]] = {}
    unlinked_pubs: dict[str, list[AssertionRecord]] = {}

    for rec in records:
        attrs = rec.attributes
        nct: str | None = None
        if rec.source == "clinicaltrials-gov":
            nct = str(attrs.get("nct_id") or rec.source_record_id).upper()
        elif attrs.get("linked_nct_id"):
            nct = str(attrs["linked_nct_id"]).upper()
        elif rec.title:
            m = NCT_RE.search(rec.title)
            if m:
                nct = m.group(1).upper()

        if nct and NCT_RE.fullmatch(nct):
            by_nct.setdefault(nct, []).append(rec)
            continue

        if rec.record_type in {"publication", "article"}:
            doi = str(attrs.get("doi") or "").strip().lower()
            pmid = str(attrs.get("pmid") or "").strip()
            norm_title = re.sub(r"[^a-z0-9]+", " ", (rec.title or "").lower()).strip()
            key = f"doi:{doi}" if doi else (f"pmid:{pmid}" if pmid else f"title:{norm_title[:120]}")
            unlinked_pubs.setdefault(key, []).append(rec)

    families: list[StudyFamily] = []
    for nct, group in sorted(by_nct.items()):
        trial_rec = next((r for r in group if r.source == "clinicaltrials-gov"), None)
        pub_ids = [r.record_id for r in group if r.source != "clinicaltrials-gov"]
        title = (trial_rec.title if trial_rec else group[0].title) or nct
        families.append(
            StudyFamily(
                study_family_id=f"study:{nct}",
                nct_id=nct,
                canonical_title=title,
                member_record_ids=[r.record_id for r in group],
                primary_trial_record_id=trial_rec.record_id if trial_rec else None,
                publication_record_ids=pub_ids,
            )
        )

    for idx, (key, group) in enumerate(sorted(unlinked_pubs.items()), start=1):
        families.append(
            StudyFamily(
                study_family_id=f"study:pubgroup-{idx:04d}",
                nct_id=None,
                canonical_title=group[0].title or key,
                member_record_ids=[r.record_id for r in group],
                primary_trial_record_id=None,
                publication_record_ids=[r.record_id for r in group],
            )
        )
    return families
