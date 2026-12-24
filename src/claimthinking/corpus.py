"""Corpus-scale operations: index sync, digests, thematic links and deep search as background jobs.

Also provides `retrieve_for_question()`, which gives the AI Assistant a token-budgeted slice of a
large corpus (search hits + relevant digests + drill-down pointers) instead of every artifact.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .digests import Digest, build_digests, build_extractive_digest, build_llm_digest, drilldown_candidates, load_digests
from .graph import ResearchVault
from .jobs import JobContext
from .models import PaperDocument
from .meaning import find_meaning_model
from .places import Route
from .privacy import ModelCallRefused
from .search import SearchIndex
from .sessions import estimate_tokens
from .thematic import build_thematic_links

NOTHING_RETRIEVED = "RETRIEVAL: Nothing found above the evidence threshold for this question."


class SourceSearchError(RuntimeError):
    """The documents could not be searched. The message is a plain sentence for the researcher."""


def index_path(space_dir: Path, view: str = "") -> Path:
    """`view`: an index of its own for a part of the project (see `mcp_server.py`)."""
    return Path(space_dir) / ".claimthinking" / (f"index-{view}.sqlite" if view else "index.sqlite")


# How long somebody who waits for an answer waits for new pages to be prepared for search by
# meaning. The rest is done by the "Update search index" job; until then those pages are found by words.
MEANING_SECONDS_WHILE_WAITING = 4.0


def open_index(space_dir: Path, view: str = "") -> SearchIndex:
    """The search index of a project, with search by meaning when this computer can do it."""
    model, note = find_meaning_model()
    return SearchIndex(index_path(space_dir, view), meaning=model, meaning_note=note)


def run_index_sync(ctx: JobContext, vault: ResearchVault, space_dir: Path) -> Dict[str, Any]:
    idx = open_index(space_dir)
    stats = idx.sync(
        list(vault.papers.values()),
        list(vault.claims.values()),
        progress=lambda d, t, m: ctx.progress(d, t, f"Indexing {m}"),
        should_cancel=ctx.should_cancel,
    )
    return {**stats, "method": idx.method()}


def run_thematic(ctx: JobContext, vault: ResearchVault) -> Dict[str, Any]:
    res = build_thematic_links(
        vault,
        progress=lambda d, t, m: ctx.progress(d, t, m),
        should_cancel=ctx.should_cancel,
    )
    return {k: res.get(k) for k in ("embedding_model", "vector_count", "paper_count", "hypothesis_count", "built_at", "cancelled")} | {
        "paper_links": len(res.get("paper_links") or []),
        "hypothesis_affinities": len(res.get("hypothesis_affinities") or []),
    }


def run_digests(
    ctx: JobContext,
    vault: ResearchVault,
    space_dir: Path,
    mode: str,
    model: str,
    route: Route,
    rebuild_all: bool = False,
) -> Dict[str, Any]:
    llm = None
    skipped_for_privacy: List[str] = []
    if mode == "llm":
        def llm(paper: PaperDocument) -> Digest:
            try:
                return build_llm_digest(paper, model=model, route=route)
            except ModelCallRefused:
                skipped_for_privacy.append(paper.id)
                return build_extractive_digest(paper)

    res = build_digests(
        space_dir,
        vault.papers,
        only_missing_or_stale=not rebuild_all,
        llm=llm,
        progress=lambda d, t, m: ctx.progress(d, t, f"Summarizing {m}"),
        should_cancel=ctx.should_cancel,
    )
    res["mode"] = mode
    res["skipped_for_privacy"] = skipped_for_privacy
    if skipped_for_privacy:
        n = len(skipped_for_privacy)
        res["note"] = (
            f"Done. {n} document{'' if n == 1 else 's'} summarized without AI: they may not go to the "
            "AI chosen for this project."
        )
    return res


def _best_passages(paper: PaperDocument, pages: List[int], terms: List[str], limit: int = 2) -> List[Dict[str, Any]]:
    """Verbatim sentences from the source pages that contain the most query terms."""
    lo, hi = (pages[0], pages[-1]) if pages else (1, 1)
    out: List[Dict[str, Any]] = []
    for pg in paper.pages:
        if not (lo <= pg.page <= hi):
            continue
        for sent in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", pg.text or "")):
            low = sent.lower()
            hits = [t for t in terms if t in low]
            if hits and 20 <= len(sent) <= 500:
                out.append({"page": pg.page, "quote": sent.strip(), "matched_terms": hits, "score": len(hits)})
    out.sort(key=lambda x: x["score"], reverse=True)
    return out[:limit]


def _search_repairing(query: str, vault: ResearchVault, space_dir: Path, limit: int, meaning_seconds: Optional[float]) -> Any:
    """Index search. A damaged index file is thrown away and built again from the documents, once."""
    path = index_path(space_dir)
    for attempt in (1, 2):
        try:
            idx = open_index(space_dir)
            idx.sync(list(vault.papers.values()), list(vault.claims.values()), meaning_seconds=meaning_seconds)
            return idx.search(query, limit=limit)
        except sqlite3.DatabaseError as exc:
            # OperationalError (locked, disk full, no permission) is not damage: the file stays.
            if attempt == 2 or type(exc) is not sqlite3.DatabaseError:
                raise
            for suffix in ("", "-wal", "-shm", "-journal"):
                Path(f"{path}{suffix}").unlink(missing_ok=True)


def deep_search(
    query: str,
    vault: ResearchVault,
    space_dir: Path,
    progress: Optional[Callable[[int, int, str], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    limit: int = 10,
    meaning_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Two-pass search: direct index hits, then digest-guided drill-down into page ranges.

    Pass 2 covers documents whose direct page hits were weak or missing but whose digest says
    the topic is treated in depth on specific pages. Every passage returned is verbatim source
    text with a page locator (canonical evidence), never a model paraphrase.
    """
    direct = _search_repairing(query, vault, space_dir, limit, meaning_seconds)
    direct_hits = [h for h in (direct.evidenced_hits + direct.unverified_hits)]
    hit_papers = {h.doc_id for h in direct_hits if h.doc_type == "paper_page"}

    digests = load_digests(space_dir)
    regions = drilldown_candidates(query, digests, exclude_papers=hit_papers, limit=limit)
    drill: List[Dict[str, Any]] = []
    for n, region in enumerate(regions, start=1):
        if should_cancel and should_cancel():
            break
        paper = vault.papers.get(region["paper_id"])
        if paper is not None:
            passages = _best_passages(paper, region["pages"], region["matched_terms"])
            if passages:
                drill.append({**region, "passages": passages})
        if progress:
            progress(n, len(regions), f"Reading {region['paper_id']} pp.{region['pages'][0]}-{region['pages'][1]}")

    return {
        "query": query,
        "found": bool(direct_hits or drill),
        "message": direct.message if direct_hits else ("Nothing found above the evidence threshold." if not drill else "Found only via document digests."),
        "direct_hits": [
            {"doc_type": h.doc_type, "doc_id": h.doc_id, "page": h.page, "score": h.score, "excerpt": h.excerpt, "verified": h.verified, "tlp": h.tlp}
            for h in direct_hits
        ],
        "drilldown": drill,
        "digests_available": len(digests),
        "papers": len(vault.papers),
        "method": direct.method,
    }


def _search_failure_reason(exc: Exception) -> str:
    text = str(exc).lower()
    if isinstance(exc, sqlite3.OperationalError) and "locked" in text:
        return "The search index is busy with another task. Try again in a moment."
    if "full" in text or getattr(exc, "errno", None) == 28:
        return "There is no space left on this computer to build the search index."
    if isinstance(exc, PermissionError) or "readonly" in text or "unable to open" in text:
        return "The search index in the project folder cannot be written. Check the folder's access rights."
    return f"The search stopped with an unexpected error ({exc.__class__.__name__})."


def retrieve_for_question(
    question: str,
    vault: ResearchVault,
    space_dir: Path,
    budget_tokens: int,
    method: Optional[Dict[str, Any]] = None,
) -> str:
    """Token-budgeted retrieval context for the AI Assistant's current question.

    Raises `SourceSearchError` when the search itself fails: an answer without its sources must
    say so, and must not look like "your documents contain nothing on this". `method`, if given, is
    filled with how the search worked (`SearchIndex.method()`).
    """
    if budget_tokens <= 0 or not question.strip():
        return ""
    parts: List[str] = []
    used = 0

    def _add(text: str) -> bool:
        nonlocal used
        cost = estimate_tokens(text) + 2
        if used + cost > budget_tokens:
            return False
        parts.append(text)
        used += cost
        return True

    try:
        res = deep_search(question, vault, space_dir, limit=6, meaning_seconds=MEANING_SECONDS_WHILE_WAITING)
    except Exception as exc:
        raise SourceSearchError(_search_failure_reason(exc)) from exc
    if method is not None:
        method.update(res.get("method") or {})
    if res["direct_hits"]:
        _add("RETRIEVED SOURCE PASSAGES FOR THIS QUESTION (verbatim, cite as [id p.N]):")
        for h in res["direct_hits"]:
            if not _add(f"- [{h['doc_id']} p.{h['page']}] {h['excerpt'][:320]}"):
                break
    if res["drilldown"]:
        _add("FOUND VIA DOCUMENT DIGESTS (read these pages for depth):")
        for d in res["drilldown"]:
            q = d["passages"][0]
            if not _add(f"- [{d['paper_id']} p.{q['page']}] {q['quote'][:300]} (more on pp.{d['pages'][0]}-{d['pages'][1]})"):
                break
    digests = load_digests(space_dir)
    mentioned = [h["doc_id"] for h in res["direct_hits"]] + [d["paper_id"] for d in res["drilldown"]]
    shown = 0
    for pid in dict.fromkeys(mentioned):
        if pid in digests and shown < 3:
            if shown == 0:
                _add("DIGESTS OF THE MOST RELEVANT PAPERS (AI synthesis, not evidence):")
            if _add(digests[pid].to_prompt_text(max_points=3)):
                shown += 1
    if not parts:
        return NOTHING_RETRIEVED
    return "\n".join(parts)
