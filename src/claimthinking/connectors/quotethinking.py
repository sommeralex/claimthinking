"""Modular optional API client for Quotethinking.

Enables cross-checking public philosophical/policy quotes and retrieving structured
thesis/antithesis/synthesis discourse frames while blocking TLP:RED / TLP:AMBER items.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..models import TLPLevel
from .peacethinking import PrivacyFirewallError

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


class QuotethinkingClient:
    """Adapter for Quotethinking `/api/v1` endpoints."""

    def __init__(
        self,
        base_url: str = "https://quotethinking-ai.vercel.app",
        api_key: Optional[str] = None,
        timeout_s: int = 15,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_s = timeout_s

    def _headers(self) -> Dict[str, str]:
        hdrs = {"Accept": "application/json"}
        if self.api_key:
            hdrs["X-Api-Key"] = self.api_key
        return hdrs

    @staticmethod
    def _enforce_tlp(tlp: TLPLevel) -> None:
        if not tlp.allows_external_api:
            raise PrivacyFirewallError(
                f"Blocked outbound Quotethinking API call: item is classified {tlp.value}. "
                "Only public items (TLP:CLEAR) may go to an outside service."
            )

    def verify_quote(
        self,
        text: str,
        author: Optional[str] = None,
        tlp: TLPLevel = TLPLevel.CLEAR,
    ) -> Dict[str, Any]:
        """Cross-check quote wording and attribution via `GET /api/v1/verify`."""
        self._enforce_tlp(tlp)
        self._require_requests()
        params: Dict[str, str] = {"text": text}
        if author:
            params["author"] = author
        resp = requests.get(
            f"{self.base_url}/api/v1/verify",
            headers=self._headers(),
            params=params,
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    def search_quotes(
        self,
        query: str,
        lang: str = "en",
        evidence: str = "verified",
        tlp: TLPLevel = TLPLevel.CLEAR,
    ) -> Dict[str, Any]:
        """Search verified quotes via `GET /api/v1/quotes`."""
        self._enforce_tlp(tlp)
        self._require_requests()
        resp = requests.get(
            f"{self.base_url}/api/v1/quotes",
            headers=self._headers(),
            params={"query": query, "lang": lang, "evidence": evidence},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    def list_debates(self, lang: str = "en") -> Dict[str, Any]:
        """List structured thesis/antithesis discourse fields via `GET /api/v1/debates`."""
        self._require_requests()
        resp = requests.get(
            f"{self.base_url}/api/v1/debates",
            headers=self._headers(),
            params={"lang": lang},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    def get_debate(self, slug: str, lang: str = "en") -> Dict[str, Any]:
        """Retrieve a specific discourse field with opposing voices via `GET /api/v1/debates/{slug}`."""
        self._require_requests()
        resp = requests.get(
            f"{self.base_url}/api/v1/debates/{slug}",
            headers=self._headers(),
            params={"lang": lang},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _require_requests() -> None:
        if requests is None:  # pragma: no cover
            raise RuntimeError("requests package required for QuotethinkingClient.")
