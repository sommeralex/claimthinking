"""Modular optional API client for Peacethinking.ai.

Enforces Claimthinking's TLP Privacy Firewall: private or sensitive items (TLP:RED
and TLP:AMBER) are strictly blocked from outbound requests.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..models import TLPLevel

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


class PrivacyFirewallError(PermissionError):
    """Raised when attempting to send restricted TLP data to an external API."""


class PeacethinkingClient:
    """Adapter for Peacethinking `/api/v1` epistemic & provenance endpoints."""

    def __init__(
        self,
        base_url: str = "https://peacethinking.ai",
        api_key: Optional[str] = None,
        timeout_s: int = 15,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_s = timeout_s

    def _headers(self) -> Dict[str, str]:
        hdrs = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            hdrs["Authorization"] = f"Bearer {self.api_key}"
        return hdrs

    @staticmethod
    def _enforce_tlp(tlp: TLPLevel) -> None:
        if not tlp.allows_external_api:
            raise PrivacyFirewallError(
                f"Blocked outbound Peacethinking API call: item is classified {tlp.value}. "
                "Only public items (TLP:CLEAR) may go to an outside service."
            )

    def get_capabilities(self, category: str = "all") -> Dict[str, Any]:
        """Fetch Peacethinking's public `/api/v1/capabilities` manifest."""
        self._require_requests()
        resp = requests.get(
            f"{self.base_url}/api/v1/capabilities",
            params={"category": category},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    def analyze_argument_strength(
        self,
        text: str,
        tlp: TLPLevel = TLPLevel.CLEAR,
        language: str = "en",
    ) -> Dict[str, Any]:
        """Evaluate Toulmin/Aristotelian argument strength via `/api/v1/analyze/argument-strength`."""
        self._enforce_tlp(tlp)
        self._require_requests()
        resp = requests.post(
            f"{self.base_url}/api/v1/analyze/argument-strength",
            headers=self._headers(),
            json={"text": text, "language": language},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    def analyze_rhetorical_integrity(
        self,
        text: str,
        tlp: TLPLevel = TLPLevel.CLEAR,
        language: str = "en",
    ) -> Dict[str, Any]:
        """Detect rhetorical asymmetry/manipulation via `/api/v1/analyze/rhetorical-integrity`."""
        self._enforce_tlp(tlp)
        self._require_requests()
        resp = requests.post(
            f"{self.base_url}/api/v1/analyze/rhetorical-integrity",
            headers=self._headers(),
            json={"text": text, "language": language},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    def verify_provenance(
        self,
        token: str,
        content: Optional[str] = None,
        tlp: TLPLevel = TLPLevel.CLEAR,
    ) -> Dict[str, Any]:
        """Verify an AI provenance marker via `/api/v1/provenance/verify`."""
        self._enforce_tlp(tlp)
        self._require_requests()
        resp = requests.post(
            f"{self.base_url}/api/v1/provenance/verify",
            headers=self._headers(),
            json={"token": token, "content": content},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _require_requests() -> None:
        if requests is None:  # pragma: no cover
            raise RuntimeError("requests package required for PeacethinkingClient.")
