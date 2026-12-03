"""Hybrid retrieval over a user's document chunks.

1. Candidate set: chunks where owner_id = user AND document_id IN (selected, ready docs).
2. BM25 lexical ranking + cosine ranking over embeddings (same embedding model only).
3. Reciprocal Rank Fusion (k=60).
4. Rerank: fused score + query-term coverage, with per-document diversity so that
   multi-paper questions see evidence from every paper.
"""

import math
import uuid
from collections import Counter
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk
from app.services.embeddings import EmbeddingProvider, tokenize

STOPWORDS = set(
    "a an the of and or in on at to for from by with as is are was were be been being this that these those "
    "it its into than then there their what which who whom how why when where does do did can could should "
    "would will may might about over under between across per vs via also not no yes i we you they he she "
    "paper papers study studies document documents explain describe compare tell me please".split()
)
MAX_CANDIDATES = 20_000


@dataclass
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    title: str
    page_start: int
    page_end: int
    section: str
    text: str
    score: float


def _terms(text: str) -> list[str]:
    return [t for t in tokenize(text) if t not in STOPWORDS and len(t) > 1]


def bm25_scores(query_terms: list[str], docs_terms: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    n = len(docs_terms)
    if n == 0 or not query_terms:
        return [0.0] * n
    avgdl = sum(len(d) for d in docs_terms) / n or 1.0
    df: Counter[str] = Counter()
    for d in docs_terms:
        df.update(set(d))
    scores = []
    q = set(query_terms)
    for d in docs_terms:
        tf = Counter(d)
        dl = len(d) or 1
        s = 0.0
        for t in q:
            if tf[t] == 0:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * dl / avgdl))
        scores.append(s)
    return scores


def _ranks(scores: list[float]) -> dict[int, int]:
    order = sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: -scores[i])
    return {i: r for r, i in enumerate(order)}


def retrieve(
    db: Session,
    *,
    owner_id: uuid.UUID,
    query: str,
    document_ids: list[uuid.UUID] | None,
    embedder: EmbeddingProvider | None,
    top_k: int = 8,
) -> list[RetrievedChunk]:
    stmt = (
        select(DocumentChunk, Document.filename, Document.title)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.owner_id == owner_id, Document.owner_id == owner_id, Document.status == "ready")
        .limit(MAX_CANDIDATES)
    )
    if document_ids is not None:
        if not document_ids:
            return []
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))
    rows = db.execute(stmt).all()
    if not rows:
        return []

    chunks = [r[0] for r in rows]
    q_terms = _terms(query)
    docs_terms = [_terms(f"{c.section} {c.text}") for c in chunks]
    lex = bm25_scores(q_terms, docs_terms)

    vec_scores = [0.0] * len(chunks)
    if embedder is not None:
        idx = [i for i, c in enumerate(chunks) if c.embedding and c.embedding_model == embedder.model_id]
        if idx:
            qv = np.asarray(embedder.embed([query])[0], dtype=np.float32)
            mat = np.asarray([chunks[i].embedding for i in idx], dtype=np.float32)
            denom = (np.linalg.norm(mat, axis=1) * (np.linalg.norm(qv) or 1.0)) + 1e-9
            sims = (mat @ qv) / denom
            for j, i in enumerate(idx):
                vec_scores[i] = max(0.0, float(sims[j]))

    lex_r, vec_r = _ranks(lex), _ranks(vec_scores)
    fused = [0.0] * len(chunks)
    for i in range(len(chunks)):
        if i in lex_r:
            fused[i] += 1.0 / (60 + lex_r[i])
        if i in vec_r:
            fused[i] += 1.0 / (60 + vec_r[i])
        if q_terms:  # rerank signal: fraction of distinct query terms present
            present = set(docs_terms[i])
            fused[i] += 0.01 * sum(1 for t in set(q_terms) if t in present) / len(set(q_terms))

    order = sorted(range(len(chunks)), key=lambda i: -fused[i])
    order = [i for i in order if fused[i] > 0] or order[:top_k]

    # per-document diversity: take each document's best chunk first, then fill by score
    picked: list[int] = []
    seen_docs: set[uuid.UUID] = set()
    for i in order:
        if chunks[i].document_id not in seen_docs:
            seen_docs.add(chunks[i].document_id)
            picked.append(i)
        if len(picked) >= top_k:
            break
    for i in order:
        if len(picked) >= top_k:
            break
        if i not in picked:
            picked.append(i)
    picked.sort(key=lambda i: -fused[i])

    return [
        RetrievedChunk(
            chunk_id=chunks[i].id,
            document_id=chunks[i].document_id,
            filename=rows[i][1],
            title=rows[i][2] or "",
            page_start=chunks[i].page_start,
            page_end=chunks[i].page_end,
            section=chunks[i].section,
            text=chunks[i].text,
            score=round(fused[i], 6),
        )
        for i in picked
    ]
