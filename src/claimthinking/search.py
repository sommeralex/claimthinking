"""Rebuildable hybrid search index (SQLite FTS5 + pluggable local embeddings).

Adheres strictly to three rules from the research guide:
1. Plain-text vault files are truth; the SQLite index is completely disposable and rebuildable.
2. Every embedding vector stores the exact embedding model identifier that produced it.
3. Evidence-backed search separates verified quotes from synthesis and refuses to guess
   when all scores fall below threshold ("Nothing found above the evidence threshold.").
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import ApprovalStatus, Claim, PaperDocument, VerificationStatus
from .utils import normalize_for_quote_match

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


DEFAULT_THRESHOLD = 0.08


@dataclass
class SearchHit:
    """Single evidence-grounded search hit."""

    doc_type: str               # paper_page | claim
    doc_id: str
    citation_key: str
    page: Optional[int]
    tlp: str
    score: float
    bm25_score: float
    semantic_score: float
    quote: str
    excerpt: str
    verified: bool
    verification_status: str
    claim_status: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvidenceSearchResponse:
    """Structured search response separating verified evidence from synthesis."""

    query: str
    found: bool
    message: str
    evidenced_hits: List[SearchHit]
    unverified_hits: List[SearchHit]
    synthesis: str
    maxims_applied: List[str] = field(default_factory=list)


class LocalHashEmbedder:
    """Deterministic zero-dependency character/token trigram embedder fallback."""

    model_name = "deterministic-hash-trigram-v1"
    dim = 128

    def embed(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-z0-9_]+", text.lower())
        for tok in tokens:
            h = hash(tok) % self.dim
            vec[h] += 1.0
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    tri = tok[i : i + 3]
                    vec[hash(tri) % self.dim] += 0.35
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class OllamaEmbedder:
    """Local Ollama embedding adapter (e.g., paraphrase-multilingual)."""

    def __init__(self, model: str = "paraphrase-multilingual:latest", base_url: str = "http://localhost:11434"):
        self.model_name = f"ollama:{model}"
        self._raw_model = model
        self.base_url = base_url.rstrip("/")

    def embed(self, text: str) -> List[float]:
        if requests is None:
            raise RuntimeError("requests package required for OllamaEmbedder.")
        resp = requests.post(
            f"{self.base_url}/api/embeddings",
            json={"model": self._raw_model, "prompt": text},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        vec = data.get("embedding") or []
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [float(v) / norm for v in vec]


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity between two equal-length normalized vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


class SearchIndex:
    """Rebuildable SQLite FTS5 + embedding index over vault papers and approved claims."""

    def __init__(self, db_path: Path, embedder: Optional[Any] = None):
        self.db_path = Path(db_path)
        self.embedder = embedder or LocalHashEmbedder()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    doc_type TEXT NOT NULL,
                    doc_id TEXT NOT NULL,
                    citation_key TEXT NOT NULL,
                    page INTEGER,
                    tlp TEXT NOT NULL,
                    text TEXT NOT NULL,
                    quote TEXT NOT NULL,
                    verified INTEGER NOT NULL DEFAULT 0,
                    verification_status TEXT NOT NULL,
                    claim_status TEXT,
                    metadata_json TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    text,
                    quote,
                    citation_key,
                    tokenize = 'unicode61'
                );
                CREATE TABLE IF NOT EXISTS embeddings (
                    chunk_id TEXT PRIMARY KEY,
                    embedding_model TEXT NOT NULL,
                    vector_json TEXT NOT NULL
                );
                """
            )

    def rebuild(self, papers: List[PaperDocument], claims: List[Claim]) -> Dict[str, int]:
        """Drop and rebuild the entire search index deterministically from plain-text files."""
        with self._connect() as conn:
            conn.execute("DELETE FROM chunks")
            conn.execute("DELETE FROM chunks_fts")
            conn.execute("DELETE FROM embeddings")

            paper_count = 0
            claim_count = 0

            for p in papers:
                for page_obj in p.pages:
                    chunk_id = f"paper:{p.id}:p{page_obj.page}"
                    clean_text = normalize_for_quote_match(page_obj.text)
                    if not clean_text:
                        continue
                    meta = {
                        "title": p.title,
                        "year": p.year,
                        "authors": p.authors,
                        "sha256": p.sha256,
                    }
                    self._insert_chunk(
                        conn=conn,
                        chunk_id=chunk_id,
                        doc_type="paper_page",
                        doc_id=p.id,
                        citation_key=p.id,
                        page=page_obj.page,
                        tlp=p.tlp.value,
                        text=f"{p.title}. {clean_text}",
                        quote=clean_text[:280],
                        verified=1,
                        verification_status="canonical_source",
                        claim_status=None,
                        metadata=meta,
                    )
                    paper_count += 1

            for c in claims:
                chunk_id = f"claim:{c.id}"
                is_verified = (
                    c.verification is not None
                    and c.verification.status == VerificationStatus.VERIFIED
                )
                v_status = c.verification.status.value if c.verification else "unverified"
                meta = {
                    "title": c.title,
                    "kind": c.kind,
                    "quantity": c.quantity,
                    "value": c.value,
                    "uncertainty": c.uncertainty,
                    "unit": c.unit,
                }
                self._insert_chunk(
                    conn=conn,
                    chunk_id=chunk_id,
                    doc_type="claim",
                    doc_id=c.id,
                    citation_key=c.source,
                    page=c.page,
                    tlp=c.tlp.value,
                    text=f"{c.title}. {c.statement}. {c.quote}",
                    quote=c.quote,
                    verified=1 if is_verified else 0,
                    verification_status=v_status,
                    claim_status=c.status.value,
                    metadata=meta,
                )
                claim_count += 1

            conn.commit()
        return {"paper_pages": paper_count, "claims": claim_count}

    def _insert_chunk(
        self,
        conn: sqlite3.Connection,
        chunk_id: str,
        doc_type: str,
        doc_id: str,
        citation_key: str,
        page: Optional[int],
        tlp: str,
        text: str,
        quote: str,
        verified: int,
        verification_status: str,
        claim_status: Optional[str],
        metadata: Dict[str, Any],
    ) -> None:
        conn.execute(
            """
            INSERT INTO chunks (
                chunk_id, doc_type, doc_id, citation_key, page, tlp,
                text, quote, verified, verification_status, claim_status, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk_id,
                doc_type,
                doc_id,
                citation_key,
                page,
                tlp,
                text,
                quote,
                verified,
                verification_status,
                claim_status,
                json.dumps(metadata),
            ),
        )
        conn.execute(
            "INSERT INTO chunks_fts (chunk_id, text, quote, citation_key) VALUES (?, ?, ?, ?)",
            (chunk_id, text, quote, citation_key),
        )
        vec = self.embedder.embed(text)
        conn.execute(
            "INSERT INTO embeddings (chunk_id, embedding_model, vector_json) VALUES (?, ?, ?)",
            (chunk_id, self.embedder.model_name, json.dumps(vec)),
        )

    def search(
        self,
        query: str,
        limit: int = 8,
        threshold: float = DEFAULT_THRESHOLD,
        include_candidates: bool = False,
        maxims: Optional[List[str]] = None,
    ) -> EvidenceSearchResponse:
        """Execute dual-track FTS5 + vector search with strict evidence vs. synthesis split."""
        clean_query = query.strip()
        if not clean_query:
            return EvidenceSearchResponse(
                query=query,
                found=False,
                message="Nothing found above the evidence threshold.",
                evidenced_hits=[],
                unverified_hits=[],
                synthesis="Empty query.",
                maxims_applied=maxims or [],
            )

        fts_terms = _build_fts_or_query(clean_query)
        q_vec = self.embedder.embed(clean_query)

        with self._connect() as conn:
            fts_scores: Dict[str, float] = {}
            if fts_terms:
                rows = conn.execute(
                    """
                    SELECT chunk_id, bm25(chunks_fts) AS rank
                    FROM chunks_fts
                    WHERE chunks_fts MATCH ?
                    LIMIT 50
                    """,
                    (fts_terms,),
                ).fetchall()
                for idx, row in enumerate(rows):
                    # Convert negative/small BM25 rank into bounded positive score
                    fts_scores[row["chunk_id"]] = 1.0 / (1.0 + idx * 0.35)

            emb_rows = conn.execute(
                """
                SELECT c.*, e.embedding_model, e.vector_json
                FROM chunks c
                JOIN embeddings e ON c.chunk_id = e.chunk_id
                """
            ).fetchall()

        scored: List[Tuple[float, SearchHit]] = []
        query_tokens = set(re.findall(r"[a-z0-9_]+", clean_query.lower()))

        for row in emb_rows:
            if (
                not include_candidates
                and row["doc_type"] == "claim"
                and row["claim_status"] != ApprovalStatus.APPROVED.value
            ):
                continue

            cid = row["chunk_id"]
            bm25 = fts_scores.get(cid, 0.0)
            sem = 0.0
            if row["embedding_model"] == self.embedder.model_name:
                vec = json.loads(row["vector_json"])
                sem = max(0.0, cosine_similarity(q_vec, vec))

            # Exact token overlap helps rerank precision for formulas/identifiers
            doc_tokens = set(re.findall(r"[a-z0-9_]+", row["text"].lower()))
            overlap = (
                len(query_tokens & doc_tokens) / max(1, len(query_tokens))
                if query_tokens
                else 0.0
            )
            combined = 0.45 * bm25 + 0.35 * sem + 0.20 * overlap
            # Maxim boost: if maxims specify empirical preference and claim is empirical
            meta = json.loads(row["metadata_json"])
            if maxims and any("experiment" in m.lower() or "empirical" in m.lower() for m in maxims):
                if meta.get("kind") == "empirical":
                    combined += 0.05

            if combined < threshold:
                continue

            hit = SearchHit(
                doc_type=row["doc_type"],
                doc_id=row["doc_id"],
                citation_key=row["citation_key"],
                page=row["page"],
                tlp=row["tlp"],
                score=round(combined, 4),
                bm25_score=round(bm25, 4),
                semantic_score=round(sem, 4),
                quote=row["quote"],
                excerpt=row["text"][:320],
                verified=bool(row["verified"]),
                verification_status=row["verification_status"],
                claim_status=row["claim_status"],
                metadata=meta,
            )
            scored.append((combined, hit))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        top_hits = [h for _, h in scored[:limit]]

        if not top_hits:
            return EvidenceSearchResponse(
                query=query,
                found=False,
                message="Nothing found above the evidence threshold.",
                evidenced_hits=[],
                unverified_hits=[],
                synthesis=(
                    "No verified passage or approved claim met the minimum relevance threshold "
                    f"({threshold:.2f}). Refusing to speculate."
                ),
                maxims_applied=maxims or [],
            )

        evidenced = [h for h in top_hits if h.verified]
        unverified = [h for h in top_hits if not h.verified]
        sources_summary = ", ".join(
            sorted({f"{h.citation_key} (p. {h.page})" for h in evidenced if h.page is not None})
        )
        synthesis = (
            f"Deterministic retrieval matched {len(evidenced)} verified source passage(s)/claim(s)"
            + (f" across {sources_summary}" if sources_summary else "")
            + (
                f" and flagged {len(unverified)} unverified item(s)."
                if unverified
                else "."
            )
        )
        return EvidenceSearchResponse(
            query=query,
            found=True,
            message=f"Found {len(top_hits)} hit(s) above threshold.",
            evidenced_hits=evidenced,
            unverified_hits=unverified,
            synthesis=synthesis,
            maxims_applied=maxims or [],
        )


def _build_fts_or_query(query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_]{2,}", query)
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"' for t in tokens[:12])
