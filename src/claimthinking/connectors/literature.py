"""Open scholarly metadata connectors (DOI content negotiation, arXiv Atom API)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any, Dict

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


def fetch_doi_bibtex(doi: str, timeout_s: int = 10) -> str:
    """Resolve BibTeX directly from doi.org via standard HTTP content negotiation."""
    if requests is None:  # pragma: no cover
        raise RuntimeError("requests package required for fetch_doi_bibtex.")
    clean_doi = doi.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    resp = requests.get(
        f"https://doi.org/{clean_doi}",
        headers={"Accept": "application/x-bibtex; charset=utf-8"},
        timeout=timeout_s,
    )
    resp.raise_for_status()
    return resp.text.strip()


def fetch_arxiv_metadata(arxiv_id: str, timeout_s: int = 10) -> Dict[str, Any]:
    """Fetch paper metadata from the public arXiv Atom API."""
    if requests is None:  # pragma: no cover
        raise RuntimeError("requests package required for fetch_arxiv_metadata.")
    clean_id = arxiv_id.strip().removeprefix("arXiv:")
    resp = requests.get(
        "https://export.arxiv.org/api/query",
        params={"id_list": clean_id},
        timeout=timeout_s,
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entry = root.find("atom:entry", ns)
    if entry is None:
        raise ValueError(f"arXiv ID not found: {clean_id}")

    title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
    summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
    published = (entry.findtext("atom:published", default="", namespaces=ns) or "").strip()
    authors = [
        (a.findtext("atom:name", default="", namespaces=ns) or "").strip()
        for a in entry.findall("atom:author", ns)
    ]
    return {
        "arxiv_id": clean_id,
        "title": " ".join(title.split()),
        "abstract": " ".join(summary.split()),
        "authors": [a for a in authors if a],
        "published": published,
        "year": int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None,
        "latex_source_url": f"https://arxiv.org/e-print/{clean_id}",
    }
