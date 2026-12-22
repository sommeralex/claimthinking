"""Rebuildable search index: by words (SQLite FTS5) and by meaning (a model on this computer).

Adheres strictly to three rules from the research guide:
1. Plain-text vault files are truth; the SQLite index is completely disposable and rebuildable.
2. Every embedding vector stores the exact embedding model identifier that produced it. The word
   index never needs a model, so searching works offline without any AI (see `meaning.py`).
3. Evidence-backed search separates verified quotes from synthesis and refuses to guess
   when all scores fall below threshold ("Nothing found above the evidence threshold.").
"""

from __future__ import annotations

import hashlib
import json
import math
import operator
import re
import sqlite3
import time
import unicodedata
import zlib
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .meaning import MeaningModel, MeaningUnavailable, split_passages
from .models import ApprovalStatus, Claim, PaperDocument, VerificationStatus
from .utils import normalize_for_quote_match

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
    # How this search worked, shown next to the results: {"by_meaning", "model", "ready", "total", "note"}.
    method: Dict[str, Any] = field(default_factory=dict)


class LocalHashEmbedder:
    """Counts words and word parts. Only for related-document links, never for search: it does not
    know meaning, and it gives every text some similarity (CT-B60)."""

    # v2: CRC32 instead of Python's per-process salted hash(); v1 vectors were not comparable
    # across server restarts, which silently broke any persisted index.
    model_name = "deterministic-hash-trigram-v2"
    dim = 128

    def embed(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-z0-9_]+", text.lower())
        for tok in tokens:
            vec[zlib.crc32(tok.encode("utf-8")) % self.dim] += 1.0
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    tri = tok[i : i + 3]
                    vec[zlib.crc32(tri.encode("utf-8")) % self.dim] += 0.35
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def cosine_similarity(a, b) -> float:
    """Compute cosine similarity between two equal-length normalized vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(map(operator.mul, a, b))


class SearchIndex:
    """Rebuildable index over vault papers and claims: words always, meaning when a model is given.

    The two halves are independent. Without the model the word index stays complete, and vectors
    already computed are kept for the next time the model is there.
    """

    def __init__(self, db_path: Path, meaning: Optional[MeaningModel] = None, meaning_note: str = ""):
        self.db_path = Path(db_path)
        self.meaning = meaning
        self.meaning_note = meaning_note  # why there is no model, for the researcher
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    # Jobs, requests, the CLI and the MCP server may use one index at the same time: a writer waits
    # this long for its turn instead of failing with "database is locked".
    LOCK_WAIT_SECONDS = 60.0

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=self.LOCK_WAIT_SECONDS)
        conn.row_factory = sqlite3.Row
        return conn

    SCHEMA_VERSION = "3"

    _SCHEMA = (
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
        )
        """,
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            chunk_id UNINDEXED,
            text,
            quote,
            citation_key,
            tokenize = 'unicode61'
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS embeddings (
            chunk_id TEXT NOT NULL,
            part INTEGER NOT NULL,
            embedding_model TEXT NOT NULL,
            vector_blob BLOB NOT NULL,
            PRIMARY KEY (chunk_id, part)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS doc_fingerprints (
            doc_key TEXT PRIMARY KEY,
            fingerprint TEXT NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks (doc_type, doc_id)",
    )

    def _init_schema(self) -> None:
        with self._connect() as conn:
            # One write transaction for the check and the change. Not executescript(): it commits
            # first, so a second job could drop tables the first one is already filling.
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE TABLE IF NOT EXISTS index_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            row = conn.execute("SELECT value FROM index_meta WHERE key = 'schema_version'").fetchone()
            if row is None or row["value"] != self.SCHEMA_VERSION:
                # The index is disposable: drop anything from an older layout and rebuild lazily.
                for table in ("chunks", "chunks_fts", "embeddings", "doc_fingerprints"):
                    conn.execute(f"DROP TABLE IF EXISTS {table}")
                conn.execute(
                    "INSERT OR REPLACE INTO index_meta (key, value) VALUES ('schema_version', ?)",
                    (self.SCHEMA_VERSION,),
                )
            for statement in self._SCHEMA:
                conn.execute(statement)

    def rebuild(self, papers: List[PaperDocument], claims: List[Claim]) -> Dict[str, int]:
        """Drop and rebuild the entire search index deterministically from plain-text files."""
        with self._connect() as conn:
            for table in ("chunks", "chunks_fts", "embeddings", "doc_fingerprints"):
                conn.execute(f"DELETE FROM {table}")
            conn.commit()
        res = self.sync(papers, claims)
        return {"paper_pages": res["paper_pages"], "claims": res["claims"]}

    @staticmethod
    def _paper_fingerprint(p: PaperDocument) -> str:
        h = hashlib.sha1()
        for part in (p.title, p.tlp.value, str(p.year), ",".join(p.authors or []), p.sha256 or ""):
            h.update(str(part).encode("utf-8", "replace") + b"\x1f")
        for pg in p.pages:
            h.update(f"{pg.page}:".encode() + (pg.text or "").encode("utf-8", "replace") + b"\x1e")
        return h.hexdigest()

    @staticmethod
    def _claim_fingerprint(c: Claim) -> str:
        v_status = c.verification.status.value if c.verification else "unverified"
        parts = (c.title, c.statement, c.quote, c.source, c.page, c.tlp.value, c.status.value, v_status,
                 c.kind, c.quantity, c.value, c.uncertainty, c.unit)
        return hashlib.sha1("\x1f".join(str(x) for x in parts).encode("utf-8", "replace")).hexdigest()

    def _delete_doc(self, conn: sqlite3.Connection, doc_type: str, doc_id: str) -> None:
        ids = [r["chunk_id"] for r in conn.execute(
            "SELECT chunk_id FROM chunks WHERE doc_type = ? AND doc_id = ?", (doc_type, doc_id)
        ).fetchall()]
        for cid in ids:
            conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (cid,))
            conn.execute("DELETE FROM embeddings WHERE chunk_id = ?", (cid,))
        conn.execute("DELETE FROM chunks WHERE doc_type = ? AND doc_id = ?", (doc_type, doc_id))

    def sync(
        self,
        papers: List[PaperDocument],
        claims: List[Claim],
        progress: Optional[Callable[[int, int, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        meaning_seconds: Optional[float] = None,
    ) -> Dict[str, int]:
        """Bring the index in line with the vault, re-indexing only documents that changed.

        The word index is always completed. Preparing passages for search by meaning takes longer;
        `meaning_seconds` limits it for a waiting researcher (None: until it is done).

        Re-indexing every page on every query does not scale past a few hundred papers; a
        fingerprint per paper / claim makes unchanged documents free. Commits every 25 documents
        so a cancelled or crashed sync keeps what it already finished.

        Several syncs may run at once. Each batch is one write transaction, and every document's
        fingerprint is read again inside it, so work another sync has finished is not repeated.
        """
        stats = {"added": 0, "updated": 0, "removed": 0, "unchanged": 0, "paper_pages": 0, "claims": 0, "cancelled": 0}
        wanted: Dict[str, Tuple[str, Any, str]] = {}
        for p in papers:
            wanted[f"paper_page:{p.id}"] = ("paper_page", p, self._paper_fingerprint(p))
        for c in claims:
            wanted[f"claim:{c.id}"] = ("claim", c, self._claim_fingerprint(c))

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = {r["doc_key"]: r["fingerprint"] for r in conn.execute("SELECT doc_key, fingerprint FROM doc_fingerprints")}
            for key in sorted(set(existing) - set(wanted)):
                doc_type, doc_id = key.split(":", 1)
                self._delete_doc(conn, doc_type, doc_id)
                conn.execute("DELETE FROM doc_fingerprints WHERE doc_key = ?", (key,))
                stats["removed"] += 1

            todo = [(k, v) for k, v in wanted.items() if existing.get(k) != v[2]]
            stats["unchanged"] = len(wanted) - len(todo)
            total = len(todo)
            for n, (key, (doc_type, obj, fp)) in enumerate(todo, start=1):
                if should_cancel and should_cancel():
                    stats["cancelled"] = 1
                    break
                if not conn.in_transaction:  # a new batch starts: another sync may have written meanwhile
                    conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT fingerprint FROM doc_fingerprints WHERE doc_key = ?", (key,)).fetchone()
                if row is not None and row["fingerprint"] == fp:
                    stats["unchanged"] += 1
                    continue
                self._delete_doc(conn, doc_type, obj.id)
                if doc_type == "paper_page":
                    stats["paper_pages"] += self._index_paper(conn, obj)
                else:
                    self._index_claim(conn, obj)
                    stats["claims"] += 1
                conn.execute(
                    "INSERT OR REPLACE INTO doc_fingerprints (doc_key, fingerprint) VALUES (?, ?)",
                    (key, fp),
                )
                stats["added" if row is None else "updated"] += 1
                if n % 25 == 0:
                    conn.commit()
                if progress:
                    progress(n, total, obj.id)
            conn.commit()
        if not stats["cancelled"]:
            stats["cancelled"] = self._prepare_meaning(progress, should_cancel, meaning_seconds)
        return stats

    def _prepare_meaning(
        self,
        progress: Optional[Callable[[int, int, str], None]],
        should_cancel: Optional[Callable[[], bool]],
        seconds: Optional[float],
    ) -> int:
        """Compute the missing vectors, in small steps that survive a stop. Returns 1 if cancelled.

        The model is asked outside any write transaction, so a slow model never locks the index.
        """
        if self.meaning is None:
            return 0
        name = self.meaning.model_name
        started = time.monotonic()
        with self._connect() as conn:
            conn.execute("DELETE FROM embeddings WHERE embedding_model != ?", (name,))
            missing = [r["chunk_id"] for r in conn.execute(
                "SELECT chunk_id FROM chunks WHERE chunk_id NOT IN (SELECT chunk_id FROM embeddings) ORDER BY rowid"
            )]
        step = 8
        for start in range(0, len(missing), step):
            if should_cancel and should_cancel():
                return 1
            if seconds is not None and time.monotonic() - started > seconds:
                return 0
            ids = missing[start : start + step]
            with self._connect() as conn:
                rows = conn.execute(f"SELECT * FROM chunks WHERE chunk_id IN ({','.join('?' * len(ids))})", ids).fetchall()
            passages = [(r["chunk_id"], r["text"], part, text) for r in rows for part, text in enumerate(_passages(r))]
            try:
                vectors = self.meaning.embed_many([p[3] for p in passages])
            except MeaningUnavailable as exc:
                self.meaning, self.meaning_note = None, str(exc)
                return 0
            with self._connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                # Another sync may have changed or removed a page while the model was working.
                now = {r["chunk_id"]: r["text"] for r in conn.execute(
                    f"SELECT chunk_id, text FROM chunks WHERE chunk_id IN ({','.join('?' * len(ids))})", ids)}
                conn.executemany(
                    "INSERT OR REPLACE INTO embeddings (chunk_id, part, embedding_model, vector_blob) VALUES (?, ?, ?, ?)",
                    [(cid, part, name, array("f", vec).tobytes())
                     for (cid, text, part, _), vec in zip(passages, vectors) if now.get(cid) == text],
                )
            if progress:
                progress(min(start + step, len(missing)), len(missing), "pages for search by meaning")
        return 0

    def method(self) -> Dict[str, Any]:
        """How a search works right now, for the page: by meaning and words, or by words only and why."""
        with self._connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
            ready = 0
            if self.meaning is not None:
                ready = int(conn.execute(
                    "SELECT COUNT(DISTINCT chunk_id) FROM embeddings WHERE embedding_model = ?", (self.meaning.model_name,)
                ).fetchone()[0])
        return {
            "by_meaning": ready > 0,
            "model": self.meaning.label if self.meaning is not None else "",
            "ready": ready,
            "total": total,
            "note": self.meaning_note if self.meaning is None else "",
        }

    def _index_paper(self, conn: sqlite3.Connection, p: PaperDocument) -> int:
        count = 0
        meta = {"title": p.title, "year": p.year, "authors": p.authors, "sha256": p.sha256}
        for page_obj in p.pages:
            clean_text = normalize_for_quote_match(page_obj.text)
            if not clean_text:
                continue
            self._insert_chunk(
                conn=conn,
                chunk_id=f"paper:{p.id}:p{page_obj.page}",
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
            count += 1
        return count

    def _index_claim(self, conn: sqlite3.Connection, c: Claim) -> None:
        is_verified = c.verification is not None and c.verification.status == VerificationStatus.VERIFIED
        self._insert_chunk(
            conn=conn,
            chunk_id=f"claim:{c.id}",
            doc_type="claim",
            doc_id=c.id,
            citation_key=c.source,
            page=c.page,
            tlp=c.tlp.value,
            text=f"{c.title}. {c.statement}. {c.quote}",
            quote=c.quote,
            verified=1 if is_verified else 0,
            verification_status=c.verification.status.value if c.verification else "unverified",
            claim_status=c.status.value,
            metadata={
                "title": c.title,
                "kind": c.kind,
                "quantity": c.quantity,
                "value": c.value,
                "uncertainty": c.uncertainty,
                "unit": c.unit,
            },
        )

    def chunk_count(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])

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

    def search(
        self,
        query: str,
        limit: int = 8,
        threshold: float = DEFAULT_THRESHOLD,
        include_candidates: bool = False,
        maxims: Optional[List[str]] = None,
    ) -> EvidenceSearchResponse:
        """Search by words and, with a model, by meaning; evidence and synthesis stay apart.

        A page counts as found when a passage is close enough in meaning, or when it contains the
        words that carry the question. Small words ("what", "the", "ist") never count.
        """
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

        terms = search_terms(clean_query)
        fts_terms = " OR ".join(t.fts() for t in terms[:12])
        q_vec: Optional[List[float]] = None
        if self.meaning is not None:
            try:
                q_vec = self.meaning.embed_many([clean_query])[0]
            except MeaningUnavailable as exc:
                self.meaning, self.meaning_note = None, str(exc)

        with self._connect() as conn:
            fts_scores: Dict[str, float] = {}
            if fts_terms:
                rows = conn.execute(
                    """
                    SELECT chunk_id, bm25(chunks_fts) AS rank
                    FROM chunks_fts
                    WHERE chunks_fts MATCH ?
                    ORDER BY rank
                    LIMIT 50
                    """,
                    (fts_terms,),
                ).fetchall()
                for idx, row in enumerate(rows):
                    # Convert negative/small BM25 rank into bounded positive score
                    fts_scores[row["chunk_id"]] = 1.0 / (1.0 + idx * 0.35)

            # Stage 1: cheap semantic score for every chunk (vector only, no text decoding).
            sem_scores: Dict[str, float] = {}
            best_part: Dict[str, int] = {}
            if q_vec is not None and self.meaning is not None:
                for row in conn.execute(
                    "SELECT chunk_id, part, vector_blob FROM embeddings WHERE embedding_model = ?",
                    (self.meaning.model_name,),
                ):
                    vec = array("f")
                    vec.frombytes(row["vector_blob"])
                    sim = max(0.0, cosine_similarity(q_vec, vec))
                    if sim >= sem_scores.get(row["chunk_id"], 0.0):
                        sem_scores[row["chunk_id"]], best_part[row["chunk_id"]] = sim, row["part"]

            # Stage 2: full scoring only for keyword hits + best semantic candidates.
            top_sem = sorted(sem_scores, key=sem_scores.get, reverse=True)[: max(200, limit * 20)]
            candidate_ids = list(dict.fromkeys(list(fts_scores) + top_sem))
            emb_rows = []
            for start in range(0, len(candidate_ids), 400):
                batch = candidate_ids[start : start + 400]
                marks = ",".join("?" for _ in batch)
                emb_rows.extend(conn.execute(f"SELECT * FROM chunks WHERE chunk_id IN ({marks})", batch).fetchall())

        scored: List[Tuple[float, SearchHit]] = []

        for row in emb_rows:
            if (
                not include_candidates
                and row["doc_type"] == "claim"
                and row["claim_status"] != ApprovalStatus.APPROVED.value
            ):
                continue

            cid = row["chunk_id"]
            bm25 = fts_scores.get(cid, 0.0)
            sem = sem_scores.get(cid, 0.0)

            # Share of the question's own words that stand on the page.
            doc_tokens = set(_tokens(row["text"]))
            overlap = sum(t.matches(doc_tokens) for t in terms) / len(terms) if terms else 0.0
            if cid in sem_scores:
                # With a meaning score, a few shared words alone are not enough ("price" in a
                # question about coffee), but a question whose words all stand there always counts.
                close = self.meaning is not None and sem >= self.meaning.min_relevance
                if not (close or overlap == 1.0 or (overlap >= 0.5 and sem >= 0.2)):
                    continue
                combined = 0.60 * sem + 0.25 * overlap + 0.15 * bm25
            else:
                if not overlap:
                    continue
                combined = 0.55 * bm25 + 0.45 * overlap
            # Maxim boost: if maxims specify empirical preference and claim is empirical
            meta = json.loads(row["metadata_json"])
            if maxims and any("experiment" in m.lower() or "empirical" in m.lower() for m in maxims):
                if meta.get("kind") == "empirical":
                    combined += 0.05

            if combined < threshold:
                continue

            quote, excerpt = row["quote"], _excerpt_around(row["text"], terms)
            if cid in best_part and sem >= 0.2:
                passage = (_passages(row) + [""] * (best_part[cid] + 1))[best_part[cid]]
                excerpt = passage or excerpt
                if row["doc_type"] == "paper_page" and passage:
                    quote = passage  # the place that answers, not the first lines of the page

            hit = SearchHit(
                doc_type=row["doc_type"],
                doc_id=row["doc_id"],
                citation_key=row["citation_key"],
                page=row["page"],
                tlp=row["tlp"],
                score=round(combined, 4),
                bm25_score=round(bm25, 4),
                semantic_score=round(sem, 4),
                quote=quote,
                excerpt=excerpt,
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
                method=self.method(),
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
            method=self.method(),
        )


def _excerpt_around(text: str, terms: List["SearchTerm"], width: int = 320) -> str:
    """Excerpt centred on the first query-term occurrence (the first 320 chars often miss the hit)."""
    if len(text) <= width:
        return text
    positions = [m.start() for m in re.finditer(r"\w+", text) if any(t.matches({_fold(m.group())}) for t in terms)]
    if not positions:
        return text[:width]
    start = max(0, min(positions) - width // 3)
    snippet = text[start : start + width]
    return ("…" if start > 0 else "") + snippet + ("…" if start + width < len(text) else "")


def _passages(row: sqlite3.Row) -> List[str]:
    """Word-for-word passages of a stored page or claim, always cut the same way."""
    text = row["text"]
    if row["doc_type"] == "paper_page":  # stored as "title. page text"; the title is not on the page
        text = text[len(str(json.loads(row["metadata_json"]).get("title") or "")) + 2 :]
    return split_passages(text)


def _fold(word: str) -> str:
    """Lower case without accents, as the word index stores it: "Kündigung" becomes "kundigung"."""
    return "".join(c for c in unicodedata.normalize("NFKD", word.lower()) if not unicodedata.combining(c))


def _tokens(text: str) -> List[str]:
    return re.findall(r"\w+", _fold(text))


# Words that say nothing about the topic of a question, English and German (already folded).
_SMALL_WORDS = frozenset("""
a about after all also am an and any are as at be because been before being but by can could did do does doing during
each find for from get give had has have having how i if in into is it its just like make many may me more most much
must my no not of on one only or other our out over per should show so some such tell than that the their them then
there these they this those through to under until up use used using was we were what when where which while who whom
whose why will with within without would you your
aber alle allem allen aller alles als also am an andere anderen auch auf aus bei beim bin bis bitte da dabei dafur damit
dann daran das dass dein dem den denn der des dessen die dies diese diesem diesen dieser dieses doch dort du durch ein
eine einem einen einer eines er es etwa etwas euch fur gab ganz geht gibt hab habe haben hat hatte hatten hier
ich ihm ihn ihnen ihr ihre im in ist ja jede jeden jeder jedes kann kein keine keinen konnen konnte mal man mehr
mein mich mir mit muss nach nicht noch nun nur ob oder ohne sehr sein seine sich sie sind so soll sollte sowie uber um
und uns unser unter vom von vor war waren warum was weil welche welchem welchen welcher welches wenn wer werden wie
wieder wieso wird wir wo wurde wurden zu zum zur zwischen
""".split())
_ENDINGS = ("ings", "ing", "ern", "en", "er", "es", "ed", "em", "e", "s", "n")


@dataclass(frozen=True)
class SearchTerm:
    """One word of a question and the forms of it that count as the same word."""

    word: str
    stem: str  # empty: the word is short, only the forms below count ("star" is not "start")

    def _forms(self) -> List[str]:
        return [self.word] + ([self.word + end for end in ("s", "e", "en")] if self.word.isalpha() else [])

    def fts(self) -> str:
        return f'"{self.stem}"*' if self.stem else " OR ".join(f'"{f}"' for f in self._forms())

    def matches(self, doc_tokens: set) -> bool:
        if self.stem:
            return any(tok.startswith(self.stem) for tok in doc_tokens)
        return any(f in doc_tokens for f in self._forms())


def search_terms(query: str) -> List[SearchTerm]:
    """The words of a question that carry its topic, each once."""
    out: List[SearchTerm] = []
    for word in dict.fromkeys(_tokens(query)):
        if word in _SMALL_WORDS or (len(word) < 2 and not word.isdigit()):
            continue
        stem = ""
        if len(word) >= 5 and word.isalpha():
            stem = next((word[: -len(e)] for e in _ENDINGS if word.endswith(e) and len(word) - len(e) >= 4), word)
        out.append(SearchTerm(word, stem))
    return out
