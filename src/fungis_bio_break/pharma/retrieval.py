"""Traceable Knowledge Graph & Study-Deduplicated Hybrid Retrieval Engine (Section 10).

Combines SQLite FTS5 BM25 lexical search, dense biomedical semantic retrieval, structured
SQL + point-in-time `prediction_cutoff` filtering, Knowledge Graph traversal, Reciprocal
Rank Fusion (RRF), cross-encoder reranking, and NCT study-family deduplication.
"""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

from pydantic import Field

from fungis_bio_break.models import StrictModel
from fungis_bio_break.pharma.ai_runtime import SequentialModelManager
from fungis_bio_break.pharma.warehouse import PharmaWarehouse

NCT_RE = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)


class HybridSearchHit(StrictModel):
    doc_id: str
    drug_id: str
    doc_kind: str
    title: str
    snippet: str
    public_date: str
    study_family_id: str
    rrf_score: float
    rerank_score: float
    channels_matched: list[str]
    evidence_source_id: str | None = None


class RetrievalQualityMetrics(StrictModel):
    k: int
    recall_at_k: float
    precision_at_k: float
    mrr: float
    ndcg_at_k: float
    duplicate_retrieval_rate: float
    citation_coverage: float
    source_diversity: int
    temporal_correctness: float = Field(description="Fraction of retrieved items respecting prediction_cutoff")


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


def _sanitize_fts_query(query: str) -> str:
    tokens = [t for t in re.findall(r"[A-Za-z0-9]+", query) if len(t) >= 2]
    if not tokens:
        return '""'
    return " OR ".join(f'"{tok}"' for tok in tokens[:16])


class HybridRetriever:
    """Point-in-time hybrid retriever with RRF fusion, cross-encoder rerank, and study deduplication."""

    def __init__(self, warehouse: PharmaWarehouse, model_manager: SequentialModelManager | None = None) -> None:
        self.warehouse = warehouse
        self.model_manager = model_manager or SequentialModelManager(permissive_only=True)

    def traverse_knowledge_graph(
        self,
        seed_entity_id: str,
        *,
        cutoff: date,
        max_hops: int = 2,
    ) -> list[dict[str, Any]]:
        """Traverse dated, provenance-linked relationships strictly up to `cutoff`."""

        visited: set[str] = {seed_entity_id}
        frontier: set[str] = {seed_entity_id}
        edges: list[dict[str, Any]] = []
        cutoff_iso = cutoff.isoformat()

        for _ in range(max(1, max_hops)):
            if not frontier:
                break
            placeholders = ",".join("?" for _ in frontier)
            params = [*frontier, *frontier, cutoff_iso]
            rows = self.warehouse.conn.execute(
                f"""
                SELECT * FROM evidence_relationships
                WHERE (subject_id IN ({placeholders}) OR object_id IN ({placeholders}))
                  AND evidence_date <= ?
                ORDER BY evidence_date DESC
                """,  # noqa: S608
                params,
            ).fetchall()
            next_frontier: set[str] = set()
            for row in rows:
                d = dict(row)
                edges.append(d)
                for endpoint in (str(d["subject_id"]), str(d["object_id"])):
                    if endpoint not in visited:
                        visited.add(endpoint)
                        next_frontier.add(endpoint)
            frontier = next_frontier
        return edges

    def _infer_study_family_id(self, doc_id: str, title: str, body: str) -> str:
        if doc_id.startswith("trial:NCT"):
            return f"study:{doc_id.split(':', 1)[1].upper()}"
        if doc_id.startswith("pub:"):
            row = self.warehouse.conn.execute(
                "SELECT clinical_trial_id, doi, pmid FROM publications WHERE publication_id = ?",
                (doc_id,),
            ).fetchone()
            if row and row["clinical_trial_id"]:
                return f"study:{str(row['clinical_trial_id']).replace('trial:', '').upper()}"
            if row and row["doi"]:
                return f"study:doi:{str(row['doi']).lower()}"
        m = NCT_RE.search(f"{title} {body}")
        if m:
            return f"study:{m.group(1).upper()}"
        return f"study:{doc_id}"

    def search(
        self,
        query: str,
        *,
        cutoff: date,
        drug_id: str | None = None,
        top_k: int = 10,
        rrf_k: int = 60,
        deduplicate_studies: bool = True,
    ) -> list[HybridSearchHit]:
        """Execute time-restricted hybrid BM25 + semantic + KG search with RRF & cross-reranking."""

        cutoff_iso = cutoff.isoformat()
        params: list[Any] = [cutoff_iso]
        drug_clause = ""
        if drug_id:
            drug_clause = " AND drug_id = ?"
            params.append(drug_id)

        # 1. Eligible time-restricted candidate corpus (time filter applied BEFORE ranking!)
        all_rows = self.warehouse.conn.execute(
            f"""
            SELECT doc_id, drug_id, doc_kind, public_date, title, body
            FROM evidence_fts
            WHERE public_date <= ?{drug_clause}
            """,  # noqa: S608
            params,
        ).fetchall()
        if not all_rows:
            return []

        corpus = {str(r["doc_id"]): dict(r) for r in all_rows}

        # Channel A: FTS5 BM25 keyword retrieval
        fts_expr = _sanitize_fts_query(query)
        bm25_ranks: dict[str, int] = {}
        if fts_expr != '""':
            fts_params: list[Any] = [fts_expr, cutoff_iso]
            if drug_id:
                fts_params.append(drug_id)
            fts_rows = self.warehouse.conn.execute(
                f"""
                SELECT doc_id, bm25(evidence_fts) AS score
                FROM evidence_fts
                WHERE evidence_fts MATCH ? AND public_date <= ?{drug_clause}
                ORDER BY score ASC
                LIMIT 50
                """,  # noqa: S608
                fts_params,
            ).fetchall()
            for rank, row in enumerate(fts_rows, start=1):
                bm25_ranks[str(row["doc_id"])] = rank

        # Channel B: Dense biomedical vector similarity
        doc_ids = list(corpus.keys())
        texts = [f"{corpus[did]['title']} {corpus[did]['body']}" for did in doc_ids]
        vecs, _ = self.model_manager.embed_texts([query, *texts], prediction_cutoff=cutoff)
        q_vec, doc_vecs = vecs[0], vecs[1:]
        dense_scored = sorted(
            ((did, _cosine(q_vec, dvec)) for did, dvec in zip(doc_ids, doc_vecs, strict=False)),
            key=lambda item: item[1],
            reverse=True,
        )
        dense_ranks = {did: rank for rank, (did, _) in enumerate(dense_scored[:50], start=1)}
        dense_map = dict(dense_scored)

        # Channel C: Knowledge Graph neighborhood boost
        kg_neighbors: set[str] = set()
        if drug_id:
            for edge in self.traverse_knowledge_graph(drug_id, cutoff=cutoff, max_hops=2):
                kg_neighbors.add(str(edge["object_id"]))
                kg_neighbors.add(str(edge["subject_id"]))

        # Reciprocal Rank Fusion (RRF) + Cross-Encoder lexical-interaction reranking
        q_terms = set(re.findall(r"[a-z0-9]{2,}", query.lower()))
        candidates: list[HybridSearchHit] = []
        for did, doc in corpus.items():
            channels: list[str] = []
            rrf = 0.0
            if did in bm25_ranks:
                rrf += 1.0 / (rrf_k + bm25_ranks[did])
                channels.append("fts5_bm25")
            if did in dense_ranks:
                rrf += 1.0 / (rrf_k + dense_ranks[did])
                channels.append("biomed_dense")
            if did in kg_neighbors:
                rrf += 1.0 / (rrf_k + 10)
                channels.append("knowledge_graph")
            if not channels:
                continue

            doc_text = f"{doc['title']} {doc['body']}".lower()
            term_cov = sum(1 for t in q_terms if t in doc_text) / max(1, len(q_terms))
            rerank = round(0.55 * rrf * 60.0 + 0.25 * max(0.0, dense_map.get(did, 0.0)) + 0.20 * term_cov, 6)
            fam_id = self._infer_study_family_id(did, str(doc["title"]), str(doc["body"]))

            ev_row = self.warehouse.conn.execute(
                """
                SELECT evidence_source_id FROM clinical_trials WHERE clinical_trial_id = ?
                UNION ALL
                SELECT evidence_source_id FROM publications WHERE publication_id = ?
                UNION ALL
                SELECT evidence_source_id FROM regulatory_documents WHERE regulatory_doc_id = ?
                LIMIT 1
                """,
                (did, did, did),
            ).fetchone()

            candidates.append(
                HybridSearchHit(
                    doc_id=did,
                    drug_id=str(doc["drug_id"]),
                    doc_kind=str(doc["doc_kind"]),
                    title=str(doc["title"]),
                    snippet=str(doc["body"])[:320],
                    public_date=str(doc["public_date"]),
                    study_family_id=fam_id,
                    rrf_score=round(rrf, 6),
                    rerank_score=rerank,
                    channels_matched=channels,
                    evidence_source_id=str(ev_row["evidence_source_id"]) if ev_row else None,
                )
            )

        # Prefer primary clinical_trial records when deduplicating a shared NCT study family
        candidates.sort(
            key=lambda h: (h.rerank_score, 1 if h.doc_kind == "clinical_trial" else 0),
            reverse=True,
        )

        if not deduplicate_studies:
            return candidates[:top_k]

        deduped: list[HybridSearchHit] = []
        seen_families: set[str] = set()
        for hit in candidates:
            if hit.study_family_id in seen_families:
                continue
            seen_families.add(hit.study_family_id)
            deduped.append(hit)
            if len(deduped) >= top_k:
                break
        return deduped


def evaluate_retrieval_quality(
    hits: list[HybridSearchHit],
    relevant_doc_ids: set[str],
    *,
    cutoff: date,
    k: int = 10,
) -> RetrievalQualityMetrics:
    """Compute Recall@K, Precision@K, MRR, nDCG@K, duplicate rate, and temporal correctness."""

    top = hits[: max(1, k)]
    if not top:
        return RetrievalQualityMetrics(
            k=k,
            recall_at_k=0.0,
            precision_at_k=0.0,
            mrr=0.0,
            ndcg_at_k=0.0,
            duplicate_retrieval_rate=0.0,
            citation_coverage=0.0,
            source_diversity=0,
            temporal_correctness=1.0,
        )

    rel_hits = [1 if h.doc_id in relevant_doc_ids else 0 for h in top]
    recall = sum(rel_hits) / max(1, len(relevant_doc_ids)) if relevant_doc_ids else 0.0
    precision = sum(rel_hits) / len(top)

    mrr = 0.0
    for idx, is_rel in enumerate(rel_hits, start=1):
        if is_rel:
            mrr = 1.0 / idx
            break

    dcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(rel_hits, start=1))
    ideal_len = min(len(relevant_doc_ids), len(top))
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_len + 1))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0

    families = [h.study_family_id for h in top]
    dup_count = len(families) - len(set(families))
    dup_rate = dup_count / len(top)

    cited = sum(1 for h in top if h.evidence_source_id) / len(top)
    diversity = len({h.doc_kind for h in top})
    cutoff_iso = cutoff.isoformat()
    temp_ok = sum(1 for h in top if h.public_date <= cutoff_iso) / len(top)

    return RetrievalQualityMetrics(
        k=k,
        recall_at_k=round(recall, 4),
        precision_at_k=round(precision, 4),
        mrr=round(mrr, 4),
        ndcg_at_k=round(ndcg, 4),
        duplicate_retrieval_rate=round(dup_rate, 4),
        citation_coverage=round(cited, 4),
        source_diversity=diversity,
        temporal_correctness=round(temp_ok, 4),
    )
