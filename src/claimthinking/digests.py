"""Document Digests: short summaries, key points and a "where to find details" page map.

Large corpora do not fit into a local model's context window, and a keyword search that misses
on the first try gives no hint where to look next. A digest per paper solves both:

- **Summary** and **key points** (each with a page locator) let the assistant ground answers on
  hundreds of documents within a small token budget.
- The **detail map** lists, per page range, the terms that page range covers in depth, so a
  search or a model that finds nothing on the first pass knows which pages to read next
  ("drill down") instead of giving up.

Digests are AI synthesis or extractive heuristics, never verified evidence. They are stored as
plain-text Markdown under `<space>/digests/<paper-id>.md` (Obsidian-compatible, inherits the
paper's TLP level) and carry the fingerprint of the source pages so stale digests are detected.
Two builders exist: a deterministic extractive one (offline, instant, used in tests) and an
optional local-model one (Ollama, TLP-guarded by the caller).
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .ai_providers import model_chat
from .models import PaperDocument
from .places import Route
from .search import search_terms
from .utils import dump_frontmatter, parse_frontmatter

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None

EXTRACTIVE_METHOD = "extractive-v1"

_STOP = set(
    """
    a an and are as at be been but by can could did do does for from had has have how if in into is it its
    may might more most no not of on or our over such than that the their them then there these they this
    those through to under up use used using was we were what when where which while who will with within
    would also both each other only same some very between across during however therefore thus here
    figure table section page et al
    """.split()
)


@dataclass
class Digest:
    paper_id: str
    title: str
    tlp: str
    method: str
    source_fingerprint: str
    generated_at: str
    summary: str
    key_points: List[Dict[str, Any]] = field(default_factory=list)  # {"text", "page"}
    detail_map: List[Dict[str, Any]] = field(default_factory=list)  # {"pages": [a, b], "terms": [...]}
    file_path: str = ""

    def to_prompt_text(self, max_points: int = 4) -> str:
        pts = "; ".join(f"{k['text']} (p.{k['page']})" for k in self.key_points[:max_points])
        details = "; ".join(
            f"pp.{d['pages'][0]}-{d['pages'][1]}: {', '.join(d['terms'][:5])}" for d in self.detail_map[:4]
        )
        return (
            f"[{self.paper_id}] {self.title} — {self.summary}"
            + (f"\n  Key points: {pts}" if pts else "")
            + (f"\n  Details in: {details}" if details else "")
        )


def page_fingerprint(paper: PaperDocument) -> str:
    h = hashlib.sha1()
    for pg in paper.pages:
        h.update(f"{pg.page}:".encode() + (pg.text or "").encode("utf-8", "replace") + b"\x1e")
    return h.hexdigest()


def _tokens(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-zA-Z][a-zA-Z0-9\-]{2,}", (text or "").lower()) if t not in _STOP]


def _sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text or "").strip())
    return [p.strip() for p in parts if 30 <= len(p.strip()) <= 400]


def build_extractive_digest(paper: PaperDocument, max_points: int = 6, group_size: int = 3) -> Digest:
    """Deterministic digest: salient sentences + per-page-range distinctive terms (no model needed)."""
    page_tokens = {pg.page: _tokens(pg.text) for pg in paper.pages}
    doc_tf = Counter(t for toks in page_tokens.values() for t in toks)
    n_pages = max(1, len(paper.pages))
    page_df = Counter(t for toks in page_tokens.values() for t in set(toks))

    def idf(term: str) -> float:
        return math.log((1 + n_pages) / (1 + page_df[term])) + 1.0

    # Key points: best-scoring sentence per page, then the overall best ones keep document order.
    scored: List[Tuple[float, int, str]] = []
    for pg in paper.pages:
        best: Optional[Tuple[float, str]] = None
        for sent in _sentences(pg.text):
            toks = _tokens(sent)
            if not toks:
                continue
            score = sum(math.log(1 + doc_tf[t]) for t in set(toks)) / (1 + 0.15 * len(toks))
            if best is None or score > best[0]:
                best = (score, sent)
        if best:
            scored.append((best[0], pg.page, best[1]))
    top = sorted(scored, key=lambda x: x[0], reverse=True)[:max_points]
    key_points = [{"text": s[:240], "page": p} for _, p, s in sorted(top, key=lambda x: x[1])]

    # Detail map: terms that are distinctive for a page range (frequent there, rare elsewhere).
    detail_map: List[Dict[str, Any]] = []
    pages_sorted = sorted(page_tokens)
    for i in range(0, len(pages_sorted), group_size):
        grp = pages_sorted[i : i + group_size]
        local = Counter(t for p in grp for t in page_tokens[p])
        ranked = sorted(local, key=lambda t: local[t] * idf(t), reverse=True)
        terms = [t for t in ranked if local[t] >= 2][:8] or ranked[:5]
        if terms:
            detail_map.append({"pages": [grp[0], grp[-1]], "terms": terms})

    summary = (paper.abstract or "").strip()
    if not summary and key_points:
        summary = " ".join(k["text"] for k in key_points[:2])
    return Digest(
        paper_id=paper.id,
        title=paper.title,
        tlp=paper.tlp.value,
        method=EXTRACTIVE_METHOD,
        source_fingerprint=page_fingerprint(paper),
        generated_at=datetime.now(timezone.utc).isoformat(),
        summary=summary[:600],
        key_points=key_points,
        detail_map=detail_map,
    )


def build_llm_digest(
    paper: PaperDocument,
    model: str,
    route: Route,
    timeout: int = 180,
) -> Digest:
    """Local-model digest. Raises `ModelCallRefused` if the paper may not be sent to the place of `route`.

    The page map always comes from the deterministic builder (exact page numbers); the model only
    rewrites the summary and key points from a condensed view of the document.
    """
    base = build_extractive_digest(paper)
    if requests is None:
        return base
    condensed = "\n".join(
        "[p.%s] %s" % (pg.page, re.sub(r"\s+", " ", pg.text or "")[:700]) for pg in paper.pages[:40]
    )
    prompt = (
        "Summarize this research paper for a researcher who must decide whether to read it.\n"
        "Return exactly:\nSUMMARY: <max 70 words>\nPOINTS:\n- <point> (p.<page>)\n(4 to 6 points, each with the page it comes from; "
        "do not invent results; say 'unclear' if unsure)\n\n"
        f"TITLE: {paper.title}\n{condensed}"
    )
    data = model_chat(
        requests, route,
        {
            "model": model,
            "stream": False,
            "think": False,
            "keep_alive": "10m",
            "options": {"temperature": 0.1, "num_predict": 500},
            "messages": [{"role": "user", "content": prompt}],
        },
        paper.tlp,
        timeout,
    )
    text = ((data.get("message") or {}).get("content") or "").strip()
    m = re.search(r"SUMMARY:\s*(.+?)(?:\n\s*POINTS:|$)", text, re.S)
    points = re.findall(r"^\s*[-*]\s*(.+?)\s*\(p\.?\s*(\d+)\)\s*$", text, re.M)
    if not m or not points:
        return base  # Unparseable model output: keep the deterministic digest rather than guessing.
    base.summary = re.sub(r"\s+", " ", m.group(1)).strip()[:600]
    base.key_points = [{"text": t[:240], "page": int(p)} for t, p in points[:6]]
    base.method = f"ollama:{model}" if route.place.built_in else f"{route.place.id}:{route.model}"
    return base


def _digest_path(space_dir: Path, paper_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "-", paper_id)
    return Path(space_dir) / "digests" / f"{safe}.md"


def save_digest(space_dir: Path, digest: Digest) -> Path:
    meta = {
        "id": f"digest-{digest.paper_id}",
        "type": "digest",
        "paper_id": digest.paper_id,
        "title": digest.title,
        "tlp": digest.tlp,
        "method": digest.method,
        "ai_synthesis": True,
        "source_fingerprint": digest.source_fingerprint,
        "generated_at": digest.generated_at,
        "key_points": digest.key_points,
        "detail_map": digest.detail_map,
    }
    body = (
        f"# Digest of [[{digest.paper_id}]]\n\n"
        "> Summary generated automatically. It is AI synthesis or extraction, **not verified evidence**. "
        "Check claims against the source pages.\n\n"
        f"## Summary\n\n{digest.summary}\n\n## Key points\n\n"
        + "\n".join(f"- {k['text']} (p. {k['page']})" for k in digest.key_points)
        + "\n\n## Where to find details\n\n"
        + "\n".join(f"- pp. {d['pages'][0]}–{d['pages'][1]}: {', '.join(d['terms'])}" for d in digest.detail_map)
        + "\n"
    )
    path = _digest_path(space_dir, digest.paper_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    tmp.replace(path)
    return path


def _load_digest_file(f: Path) -> Optional[Digest]:
    try:
        meta, body = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    pid = str(meta.get("paper_id") or "")
    if not pid:
        return None
    m = re.search(r"## Summary\s+(.+?)\s+## Key points", body, re.S)
    return Digest(
        paper_id=pid,
        title=str(meta.get("title") or pid),
        tlp=str(meta.get("tlp") or "TLP:RED"),
        method=str(meta.get("method") or ""),
        source_fingerprint=str(meta.get("source_fingerprint") or ""),
        generated_at=str(meta.get("generated_at") or ""),
        summary=(m.group(1).strip() if m else ""),
        key_points=list(meta.get("key_points") or []),
        detail_map=list(meta.get("detail_map") or []),
        file_path=str(f),
    )


def load_digests(space_dir: Path) -> Dict[str, Digest]:
    from .graph import _cached_parse  # mtime-keyed parse cache shared with the vault loader

    out: Dict[str, Digest] = {}
    ddir = Path(space_dir) / "digests"
    if not ddir.exists():
        return out
    for f in sorted(ddir.glob("*.md")):
        d = _cached_parse(f, _load_digest_file)
        if d is not None:
            out[d.paper_id] = d
    return out


def digest_status(papers: Dict[str, PaperDocument], digests: Dict[str, Digest]) -> Dict[str, Any]:
    missing = [pid for pid in papers if pid not in digests]
    stale = [pid for pid, d in digests.items() if pid in papers and d.source_fingerprint != page_fingerprint(papers[pid])]
    return {"papers": len(papers), "digests": len([d for d in digests if d in papers]), "missing": missing, "stale": stale}


def build_digests(
    space_dir: Path,
    papers: Dict[str, PaperDocument],
    only_missing_or_stale: bool = True,
    llm: Optional[Callable[[PaperDocument], Digest]] = None,
    progress: Optional[Callable[[int, int, str], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Create or refresh digests. `llm` (optional) builds one digest per paper with a local model."""
    existing = load_digests(space_dir)
    todo = [
        p for pid, p in sorted(papers.items())
        if not only_missing_or_stale or pid not in existing or existing[pid].source_fingerprint != page_fingerprint(p)
    ]
    done, failed = 0, []
    for n, paper in enumerate(todo, start=1):
        if should_cancel and should_cancel():
            break
        try:
            digest = llm(paper) if llm else build_extractive_digest(paper)
        except Exception as exc:  # model failure for one paper must not stop the batch
            failed.append({"paper_id": paper.id, "error": str(exc)[:200]})
            digest = build_extractive_digest(paper)
        save_digest(space_dir, digest)
        done += 1
        if progress:
            progress(n, len(todo), paper.id)
    return {"built": done, "planned": len(todo), "failed": failed}


def drilldown_candidates(
    query: str,
    digests: Dict[str, Digest],
    exclude_papers: Optional[set] = None,
    limit: int = 8,
) -> List[Dict[str, Any]]:
    """Use digest detail maps to point at page ranges worth reading when direct search misses.

    Returns `[{paper_id, title, pages: [a, b], matched_terms, score}]`, best first.
    """
    q_terms = {w for w in _tokens(query) if search_terms(w)}  # without small words such as "what"
    if not q_terms:
        return []
    out: List[Dict[str, Any]] = []
    for pid, d in digests.items():
        if exclude_papers and pid in exclude_papers:
            continue
        summary_terms = set(_tokens(d.summary + " " + " ".join(k.get("text", "") for k in d.key_points)))
        for region in d.detail_map:
            matched = sorted(q_terms & set(region.get("terms") or []))
            also = sorted((q_terms & summary_terms) - set(matched))
            score = len(matched) * 1.0 + len(also) * 0.3
            if matched:
                out.append(
                    {
                        "paper_id": pid,
                        "title": d.title,
                        "tlp": d.tlp,
                        "pages": region["pages"],
                        "matched_terms": matched,
                        "score": round(score / max(1, len(q_terms)), 3),
                    }
                )
    out.sort(key=lambda x: x["score"], reverse=True)
    return out[:limit]
