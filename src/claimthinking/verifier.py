"""Deterministic verbatim quote verification against canonical paper text.

Core zero-trust epistemic rule: AI proposes claims and quotes; deterministic code
proves whether the quoted string actually appears on the cited page (or anywhere in
the paper) after line-wrap and hyphenation normalization.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List, Optional

from .models import (
    Claim,
    PageText,
    PaperDocument,
    QuoteVerificationResult,
    VerificationStatus,
)
from .utils import normalize_for_quote_match


def verify_quote_against_paper(
    quote: str,
    paper: Optional[PaperDocument],
    cited_page: Optional[int] = None,
    citation_key: str = "",
) -> QuoteVerificationResult:
    """Verify that `quote` occurs verbatim inside `paper`.

    Checks the cited page first (if provided), then scans all pages to catch wrong
    page citations, and computes best fuzzy similarity if tampered or paraphrased.
    """
    key = citation_key or (paper.id if paper else "")
    norm_quote = normalize_for_quote_match(quote)
    if not norm_quote:
        return QuoteVerificationResult(
            status=VerificationStatus.UNVERIFIED,
            citation_key=key,
            page=cited_page,
            quote=quote,
            reason="Empty quote supplied.",
        )

    if paper is None or not paper.pages:
        return QuoteVerificationResult(
            status=VerificationStatus.MISSING_SOURCE,
            citation_key=key,
            page=cited_page,
            quote=quote,
            reason=f"Source document '{key}' or its canonical page text was not found in vault.",
        )

    # 1. Exact check on cited page first
    if cited_page is not None:
        page_obj = next((p for p in paper.pages if p.page == cited_page), None)
        if page_obj is not None:
            hit = _find_exact_span(norm_quote, page_obj)
            if hit is not None:
                return hit(key, cited_page, quote)

    # 2. Scan all pages (either no page given, or cited page number was off)
    for page_obj in paper.pages:
        hit = _find_exact_span(norm_quote, page_obj)
        if hit is not None:
            res = hit(key, cited_page, quote)
            if cited_page is not None and page_obj.page != cited_page:
                res.status = VerificationStatus.MISMATCH
                res.reason = (
                    f"Verbatim quote exists on page {page_obj.page}, "
                    f"not on cited page {cited_page}."
                )
            return res

    # 3. Not found verbatim -> compute closest window similarity for diagnostics
    best_sim = 0.0
    best_page: Optional[int] = None
    best_excerpt = ""
    for page_obj in paper.pages:
        norm_page = normalize_for_quote_match(page_obj.text)
        sim, excerpt = _best_window_similarity(norm_quote, norm_page)
        if sim > best_sim:
            best_sim = sim
            best_page = page_obj.page
            best_excerpt = excerpt

    return QuoteVerificationResult(
        status=VerificationStatus.MISMATCH if best_sim >= 0.45 else VerificationStatus.UNVERIFIED,
        citation_key=key,
        page=cited_page,
        quote=quote,
        matched_page=best_page,
        similarity=round(best_sim, 3),
        context_excerpt=best_excerpt,
        reason=(
            f"Quote not found verbatim (best similarity {best_sim:.2f} on p. {best_page}). "
            "Possible tampering, paraphrase, or OCR drift."
        ),
    )


def _find_exact_span(norm_quote: str, page_obj: PageText):
    norm_page = normalize_for_quote_match(page_obj.text)
    idx = norm_page.find(norm_quote)
    if idx == -1:
        return None

    start_ctx = max(0, idx - 80)
    end_ctx = min(len(norm_page), idx + len(norm_quote) + 80)
    excerpt = norm_page[start_ctx:end_ctx]

    def builder(key: str, cited_page: Optional[int], raw_quote: str) -> QuoteVerificationResult:
        return QuoteVerificationResult(
            status=VerificationStatus.VERIFIED,
            citation_key=key,
            page=cited_page if cited_page is not None else page_obj.page,
            quote=raw_quote,
            matched_page=page_obj.page,
            char_start=idx,
            char_end=idx + len(norm_quote),
            similarity=1.0,
            context_excerpt=excerpt,
            reason=f"Exact verbatim match verified on page {page_obj.page}.",
        )

    return builder


def _best_window_similarity(needle: str, haystack: str) -> tuple[float, str]:
    if not haystack:
        return 0.0, ""
    if len(haystack) <= len(needle) + 40:
        ratio = SequenceMatcher(None, needle.lower(), haystack.lower()).ratio()
        return ratio, haystack[:240]

    n_words = needle.split()
    h_words = haystack.split()
    if not n_words or not h_words:
        return 0.0, ""

    win = min(len(h_words), max(len(n_words) + 4, len(n_words)))
    step = max(1, win // 4)
    best = 0.0
    best_seg = ""
    needle_low = needle.lower()

    for i in range(0, max(1, len(h_words) - win + 1), step):
        seg = " ".join(h_words[i : i + win])
        ratio = SequenceMatcher(None, needle_low, seg.lower()).ratio()
        if ratio > best:
            best = ratio
            best_seg = seg
    return best, best_seg


def verify_all_claims(
    claims: List[Claim],
    papers_by_id: Dict[str, PaperDocument],
) -> List[Claim]:
    """Attach deterministic verification results to every claim in place."""
    for claim in claims:
        paper = papers_by_id.get(claim.source)
        claim.verification = verify_quote_against_paper(
            quote=claim.quote,
            paper=paper,
            cited_page=claim.page,
            citation_key=claim.source,
        )
    return claims
