"""Automatic thematic cross-document linking and optional local-LLM candidate extraction.

Computes cross-document similarity across ingested papers, claims, and hypotheses
using embeddings + keyword overlap (and optional local Ollama extraction), storing
candidate thematic relations in the NoSQL store for visual exploration and human approval.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from .ai_providers import ask_model_json
from .graph import ResearchVault
from .models import TLPLevel
from .meaning import find_meaning_model, split_passages
from .privacy import strictest_tlp
from .search import LocalHashEmbedder, cosine_similarity
from .stores import JsonFileNoSQLStore, SQLiteVectorStore
from .verifier import verify_quote_against_paper


_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "into", "across", "during", "than", "over", "under", "using", "between",
    "which", "their", "also", "have", "been", "only", "both", "more", "than",
}


def _extract_keywords(text: str) -> set:
    tokens = re.findall(r"[a-z0-9]{4,}", (text or "").lower())
    return {t for t in tokens if t not in _STOPWORDS}


class _WholeTextEmbedder:
    """One vector for a long text: the mean of its passages (the model reads about 400 characters)."""

    def __init__(self, model: Any):
        self.model_name = model.model_name
        self._model = model

    def embed(self, text: str) -> List[float]:
        vectors = self._model.embed_many(split_passages(text) or [text or " "])
        mean = [sum(col) / len(vectors) for col in zip(*vectors)]
        norm = math.sqrt(sum(v * v for v in mean)) or 1.0
        return [v / norm for v in mean]


def build_thematic_links(
    vault: ResearchVault,
    use_ollama_embeddings: bool = False,
    min_score: float = 0.22,
    top_k: int = 5,
    progress: Optional[Callable[[int, int, str], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    store: bool = True,
) -> Dict[str, Any]:
    """Compute cross-document thematic links across papers and hypotheses.

    Keeps only the `top_k` strongest neighbours per paper and per hypothesis: storing every
    pair above a loose threshold grows quadratically (400 papers -> ~80k links) and floods
    both the store and the browser. Results are written once per collection and read back
    cheaply by `load_thematic_links()`; this function is meant to run as a background job.
    """
    embedder: Any = LocalHashEmbedder()
    if use_ollama_embeddings:
        # `embedding_model` in the result names what was used, also when the model is not there.
        model, _ = find_meaning_model()
        if model is not None:
            embedder = _WholeTextEmbedder(model)

    pids = sorted(vault.papers)
    hids = sorted(vault.hypotheses)
    total_steps = len(pids) * 2 + len(hids)
    step = 0

    def _tick(label: str) -> bool:
        nonlocal step
        step += 1
        if progress:
            progress(step, total_steps, label)
        return bool(should_cancel and should_cancel())

    paper_kws: Dict[str, set] = {}
    paper_vecs: Dict[str, List[float]] = {}
    vec_rows: List[Tuple[str, List[float], str, Dict[str, Any]]] = []
    for pid in pids:
        p = vault.papers[pid]
        full_txt = f"{p.title}. {p.abstract}. " + " ".join(pg.text for pg in p.pages)
        paper_kws[pid] = _extract_keywords(full_txt)
        vec = embedder.embed(full_txt[:4000])
        paper_vecs[pid] = vec
        vec_rows.append((f"paper:{pid}", vec, embedder.model_name, {"kind": "paper", "id": pid, "title": p.title, "tlp": p.tlp.value}))
        if _tick(f"embed {pid}"):
            return {"cancelled": True, "embedding_model": embedder.model_name, "paper_links": [], "hypothesis_affinities": []}

    hyp_vecs: Dict[str, List[float]] = {}
    hyp_kws: Dict[str, set] = {}
    for hid in hids:
        h = vault.hypotheses[hid]
        htxt = f"{h.title}. {h.statement}. {h.falsification_criterion}"
        hyp_kws[hid] = _extract_keywords(htxt)
        vec = embedder.embed(htxt)
        hyp_vecs[hid] = vec
        vec_rows.append((f"hyp:{hid}", vec, embedder.model_name, {"kind": "hypothesis", "id": hid, "title": h.title, "tlp": h.tlp.value}))
        _tick(f"embed {hid}")

    if store:
        vstore = SQLiteVectorStore(vault.root / ".claimthinking" / "vectors.sqlite")
        vstore.reset()
        vstore.upsert_many(vec_rows)

    # 1. Paper <-> Paper: top-k neighbours per paper, de-duplicated across both directions.
    best: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for a in pids:
        cands: List[Tuple[float, str, List[str]]] = []
        for b in pids:
            if a == b:
                continue
            inter = paper_kws[a] & paper_kws[b]
            sim = cosine_similarity(paper_vecs[a], paper_vecs[b])
            jaccard = len(inter) / max(1, len(paper_kws[a] | paper_kws[b]))
            score = round(0.65 * sim + 0.35 * jaccard, 3)
            if score >= min_score:
                cands.append((score, b, sorted(inter)[:8]))
        cands.sort(key=lambda x: x[0], reverse=True)
        for score, b, shared in cands[:top_k]:
            key = (a, b) if a < b else (b, a)
            if key in best:
                continue
            best[key] = {
                "id": f"TL-{key[0]}-{key[1]}",
                "source": key[0],
                "target": key[1],
                "relation": "thematically_related",
                "score": score,
                "shared_terms": shared,
                "tlp_boundary": (
                    "TLP:RED"
                    if (vault.papers[key[0]].tlp == TLPLevel.RED or vault.papers[key[1]].tlp == TLPLevel.RED)
                    else "TLP:CLEAR"
                ),
            }
        if _tick(f"compare {a}"):
            return {"cancelled": True, "embedding_model": embedder.model_name, "paper_links": [], "hypothesis_affinities": []}
    paper_links = sorted(best.values(), key=lambda x: x["score"], reverse=True)

    # 2. Paper <-> Hypothesis affinity: top-k papers per hypothesis.
    existing_paper_hyp_pairs = set()
    for c in vault.claims.values():
        for h in c.supports + c.contradicts:
            existing_paper_hyp_pairs.add((c.source, h))

    affinity_links: List[Dict[str, Any]] = []
    for hid in hids:
        cands_h: List[Dict[str, Any]] = []
        for pid in pids:
            sim = cosine_similarity(paper_vecs[pid], hyp_vecs[hid])
            shared = sorted(paper_kws[pid] & hyp_kws[hid])[:6]
            score = round(0.70 * sim + 0.30 * (len(shared) / 6.0), 3)
            if score >= min_score:
                cands_h.append(
                    {
                        "id": f"AFF-{pid}-{hid}",
                        "paper_id": pid,
                        "hypothesis_id": hid,
                        "score": score,
                        "shared_terms": shared,
                        "already_linked_via_claim": (pid, hid) in existing_paper_hyp_pairs,
                    }
                )
        cands_h.sort(key=lambda x: x["score"], reverse=True)
        affinity_links.extend(cands_h[:top_k])
    affinity_links.sort(key=lambda x: x["score"], reverse=True)

    meta = {
        "embedding_model": embedder.model_name,
        "vector_count": len(vec_rows),
        "paper_count": len(pids),
        "hypothesis_count": len(hids),
        "top_k": top_k,
        "built_at": datetime.now(timezone.utc).isoformat(),
    }
    if store:
        nosql = JsonFileNoSQLStore(vault.root / ".claimthinking" / "nosql")
        nosql.replace_collection("thematic_links", {l["id"]: l for l in paper_links})
        nosql.replace_collection("hypothesis_affinities", {a["id"]: a for a in affinity_links})
        nosql.replace_collection("thematic_meta", {"latest": meta})

    return {**meta, "paper_links": paper_links, "hypothesis_affinities": affinity_links}


def load_thematic_links(vault: ResearchVault, max_links: int = 300) -> Dict[str, Any]:
    """Read the last computed thematic links without recomputing (cheap; safe per request).

    `stale` is True when nothing was computed yet or the paper/hypothesis count changed since.
    """
    nosql = JsonFileNoSQLStore(vault.root / ".claimthinking" / "nosql")
    meta = (nosql.get("thematic_meta", "latest") or {})
    links = [l for l in nosql.list_all("thematic_links") if l.get("source") in vault.papers and l.get("target") in vault.papers]
    affs = [a for a in nosql.list_all("hypothesis_affinities") if a.get("paper_id") in vault.papers and a.get("hypothesis_id") in vault.hypotheses]
    links.sort(key=lambda x: x.get("score", 0), reverse=True)
    affs.sort(key=lambda x: x.get("score", 0), reverse=True)
    stale = (
        not meta
        or meta.get("paper_count") != len(vault.papers)
        or meta.get("hypothesis_count") != len(vault.hypotheses)
    )
    return {
        "embedding_model": meta.get("embedding_model", ""),
        "vector_count": meta.get("vector_count", 0),
        "built_at": meta.get("built_at", ""),
        "stale": stale,
        "total_paper_links": len(links),
        "paper_links": links[:max_links],
        "hypothesis_affinities": affs[:max_links],
    }


def _claim_items(data: Any) -> Any:
    """The list of claims in the answer: a list, {"claims": [...]}, or one claim on its own."""
    if isinstance(data, dict):
        return data["claims"] if "claims" in data else [data]
    return data


def _claim_problems(data: Any) -> List[str]:
    items = _claim_items(data)
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        return ["The answer must be a list of claims."]
    return [
        f'Claim {n} has no "{key}".'
        for n, item in enumerate(items, 1)
        for key in ("quote", "statement")
        if not isinstance(item.get(key), str) or not item[key].strip()
    ]


def propose_claims_with_local_ollama(
    vault: ResearchVault,
    paper_id: str,
    model: str = "qwen4:35b-a3b",
    asker: Any = None,
    route: Any = None,
) -> Dict[str, Any]:
    """Ask the AI of this project to propose candidate claims + verbatim quotes, then verify immediately."""
    paper = vault.papers.get(paper_id)
    if paper is None:
        raise KeyError(f"Unknown paper: {paper_id}")

    hyp_list = "\n".join(f"- {h.id}: {h.title}" for h in sorted(vault.hypotheses.values(), key=lambda x: x.id))
    pages_txt = "\n\n".join(f"[Page {pg.page}]\n{pg.text}" for pg in paper.pages[:4])

    prompt = (
        f"Extract up to 2 atomic scientific claims from paper '{paper.id}'.\n"
        f"Available hypotheses:\n{hyp_list}\n\n"
        "Return ONLY valid JSON array of objects with keys: "
        '{"title", "page", "quote", "statement", "relation" ("supports"|"contradicts"|"neutral"), "hypothesis_id"}.\n'
        "CRITICAL: 'quote' MUST be copied word-for-word verbatim from the page text below.\n\n"
        f"{pages_txt[:5000]}"
    )

    # The prompt also names every hypothesis, so the strictest of all these levels decides.
    data, reply = ask_model_json(
        [
            {"role": "system", "content": "You are an exact scientific claim extractor. Never alter quotes."},
            {"role": "user", "content": prompt},
        ],
        tlp=strictest_tlp([paper.tlp] + [h.tlp for h in vault.hypotheses.values()]),
        find_problems=_claim_problems,
        model=model,
        max_tokens=1000,
        asker=asker,
        temperature=0.0,
        timeout=90,
        route=route,
    )
    items = _claim_items(data)

    verified_proposals: List[Dict[str, Any]] = []
    for item in items:
        quote = item["quote"]
        page_num = item.get("page")
        vres = verify_quote_against_paper(
            quote=quote,
            paper=paper,
            cited_page=int(page_num) if isinstance(page_num, (int, float)) else None,
            citation_key=paper.id,
        )
        verified_proposals.append(
            {
                "paper_id": paper.id,
                "title": str(item.get("title") or "Candidate Claim"),
                "page": vres.matched_page or page_num,
                "quote": quote,
                "statement": item["statement"],
                "relation": str(item.get("relation") or "neutral"),
                "hypothesis_id": str(item.get("hypothesis_id") or ""),
                "quote_verification_status": vres.status.value,
                "quote_verified": vres.status.value == "verified",
                "verification_reason": vres.reason,
            }
        )

    return {
        "model": f"{reply.provider}:{reply.model}",
        "paper_id": paper.id,
        "tlp": paper.tlp.value,
        "proposals": verified_proposals,
    }
