"""Optional modular connectors for literature databases and sibling *thinking ecosystems."""

from .literature import fetch_arxiv_metadata, fetch_doi_bibtex
from .peacethinking import PeacethinkingClient
from .quotethinking import QuotethinkingClient

__all__ = [
    "PeacethinkingClient",
    "QuotethinkingClient",
    "fetch_arxiv_metadata",
    "fetch_doi_bibtex",
]
