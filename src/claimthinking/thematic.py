"""Automatic thematic cross-document linking and optional local-LLM candidate extraction.

Computes cross-document similarity across ingested papers, claims, and hypotheses
using embeddings + keyword overlap (and optional local Ollama extraction), storing
candidate thematic relations in the NoSQL store for visual exploration and human approval.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .graph import ResearchVault
from .models import TLPLevel
from .search import LocalHashEmbedder, OllamaEmbedder, cosine_similarity
from .stores import JsonFileNoSQLStore, SQLiteVectorStore
from .verifier import verify_quote_against_paper

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "into", "across", "during", "than", "over", "under", "using", "between",
    "which", "their", "also", "have", "been", "only", "both", "more", "than",
}


def _extract_keywords(text: str) -> set:
    tokens = re.findall(r"[a-z0-9]{4,}", (text or "").lower())
    return {t for t in tokens if t not in _STOPWORDS}


def build_thematic_links(
    vault: ResearchVault,
    use_ollama_embeddings: bool = False,
    min_score: float = 0.22,
) -> Dict[str, Any]:
    """Compute cross-document thematic links across papers and hypotheses.

    Populates the pluggable VectorStore + NoSQLDocumentStore deterministically and
    discovers shared thematic clusters and paper-to-hypothesis affinity candidates.
    """
    embedder: Any = LocalHashEmbedder()
    if use_ollama_embeddings:
        try:
            test_emb = OllamaEmbedder()
            test_emb.embed("test")
            embedder = test_emb
        except Exception:
            embedder = LocalHashEmbedder()

    vstore = SQLiteVectorStore(vault.root / ".claimthinking" / "vectors.sqlite")
    vstore.reset()
    nosql = JsonFileNoSQLStore(vault.root / ".claimthinking" / "nosql")

    paper_texts: Dict[str, str] = {}
    paper_kws: Dict[str, set] = {}
    paper_vecs: Dict[str, List[float]] = {}

    for pid, p in sorted(vault.papers.items()):
        full_txt = f"{p.title}. {p.abstract}. " + " ".join(pg.text for pg in p.pages)
        paper_texts[pid] = full_txt
        paper_kws[pid] = _extract_keywords(full_txt)
        vec = embedder.embed(full_txt[:4000])
        paper_vecs[pid] = vec
        vstore.upsert(
            item_id=f"paper:{pid}",
            vector=vec,
            model_name=embedder.model_name,
            payload={"kind": "paper", "id": pid, "title": p.title, "tlp": p.tlp.value},
        )

    hyp_vecs: Dict[str, List[float]] = {}
    hyp_kws: Dict[str, set] = {}
    for hid, h in sorted(vault.hypotheses.items()):
        htxt = f"{h.title}. {h.statement}. {h.falsification_criterion}"
        hyp_kws[hid] = _extract_keywords(htxt)
        vec = embedder.embed(htxt)
        hyp_vecs[hid] = vec
        vstore.upsert(
            item_id=f"hyp:{hid}",
            vector=vec,
            model_name=embedder.model_name,
            payload={"kind": "hypothesis", "id": hid, "title": h.title, "tlp": h.tlp.value},
        )

    # 1. Paper <-> Paper thematic links
    paper_links: List[Dict[str, Any]] = []
    pids = sorted(vault.papers)
    for i in range(len(pids)):
        for j in range(i + 1, len(pids)):
            a, b = pids[i], pids[j]
            sim = cosine_similarity(paper_vecs[a], paper_vecs[b])
            shared = sorted(paper_kws[a] & paper_kws[b])[:8]
            jaccard = len(paper_kws[a] & paper_kws[b]) / max(1, len(paper_kws[a] | paper_kws[b]))
            score = round(0.65 * sim + 0.35 * jaccard, 3)
            if score >= min_score or len(shared) >= 3:
                link = {
                    "id": f"TL-{a}-{b}",
                    "source": a,
                    "target": b,
                    "relation": "thematically_related",
                    "score": score,
                    "shared_terms": shared,
                    "tlp_boundary": (
                        "TLP:RED"
                        if (vault.papers[a].tlp == TLPLevel.RED or vault.papers[b].tlp == TLPLevel.RED)
                        else "TLP:CLEAR"
                    ),
                }
                paper_links.append(link)
                nosql.put("thematic_links", link["id"], link)

    # 2. Paper <-> Hypothesis affinity proposals (highlights papers not yet linked via claims)
    existing_paper_hyp_pairs = set()
    for c in vault.claims.values():
        for h in c.supports + c.contradicts:
            existing_paper_hyp_pairs.add((c.source, h))

    affinity_links: List[Dict[str, Any]] = []
    for pid in pids:
        for hid in sorted(vault.hypotheses):
            sim = cosine_similarity(paper_vecs[pid], hyp_vecs[hid])
            shared = sorted(paper_kws[pid] & hyp_kws[hid])[:6]
            score = round(0.70 * sim + 0.30 * (len(shared) / 6.0), 3)
            if score >= min_score or len(shared) >= 2:
                affinity = {
                    "id": f"AFF-{pid}-{hid}",
                    "paper_id": pid,
                    "hypothesis_id": hid,
                    "score": score,
                    "shared_terms": shared,
                    "already_linked_via_claim": (pid, hid) in existing_paper_hyp_pairs,
                }
                affinity_links.append(affinity)
                nosql.put("hypothesis_affinities", affinity["id"], affinity)

    paper_links.sort(key=lambda x: x["score"], reverse=True)
    affinity_links.sort(key=lambda x: x["score"], reverse=True)

    return {
        "embedding_model": embedder.model_name,
        "vector_count": vstore.count(),
        "paper_links": paper_links,
        "hypothesis_affinities": affinity_links,
    }


def propose_claims_with_local_ollama(
    vault: ResearchVault,
    paper_id: str,
    model: str = "qwen4:35b-a3b",
    base_url: str = "http://localhost:11434",
) -> Dict[str, Any]:
    """Ask local Ollama to propose candidate claims + verbatim quotes, then verify immediately."""
    if requests is None:
        raise RuntimeError("requests package required for local Ollama extraction.")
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

    resp = requests.post(
        f"{base_url.rstrip('/')}/api/chat",
        json={
            "model": model,
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0.0, "num_predict": 600},
            "messages": [
                {"role": "system", "content": "You are an exact scientific claim extractor. Never alter quotes."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=90,
    )
    resp.raise_for_status()
    raw_content = (resp.json().get("message") or {}).get("content") or "[]"
    parsed = json.loads(raw_content)
    items = parsed if isinstance(parsed, list) else parsed.get("claims", [parsed])

    verified_proposals: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        quote = str(item.get("quote") or "")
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
                "statement": str(item.get("statement") or ""),
                "relation": str(item.get("relation") or "neutral"),
                "hypothesis_id": str(item.get("hypothesis_id") or ""),
                "quote_verification_status": vres.status.value,
                "quote_verified": vres.status.value == "verified",
                "verification_reason": vres.reason,
            }
        )

    return {
        "model": f"ollama:{model}",
        "paper_id": paper.id,
        "tlp": paper.tlp.value,
        "proposals": verified_proposals,
    }
