"""The one rule that decides whether project content may be sent to an AI (AGENTS.md section 2.4).

Only public items (`TLP:CLEAR`) may leave this computer, unless the researcher recorded a decision for
the project and the place (`places.py`, CT-B84). `ollama_http` and `place_http` apply this rule to every
request that carries text, so a feature cannot forget it or use a rule of its own.
"""

from __future__ import annotations

import ipaddress
import urllib.parse
from typing import Any, Iterable

from .models import TLPLevel

LOCAL_NAMES = {"localhost", "host.docker.internal"}

# Strictest first: the level of a combined input is the strictest level among its parts.
_STRICTNESS = [TLPLevel.RED, TLPLevel.AMBER, TLPLevel.GREEN, TLPLevel.CLEAR]

# For requests whose text is fixed in the code (speed test, "Hello World"). Never for anything a
# researcher wrote or uploaded; tests/test_privacy_gate.py lists the functions that may use it.
NO_PROJECT_CONTENT = TLPLevel.CLEAR


class ModelCallRefused(Exception):
    """The input may not go to this destination. Nothing was sent.

    `code`: "privacy_refused", "decision_needed" (the researcher can allow it for this project) or
    "place_changed" (the page showed another destination).
    """

    def __init__(self, message: str, code: str = "privacy_refused", level: Any = None):
        super().__init__(message)
        self.code = code
        self.level = level


def is_local_endpoint(url: str) -> bool:
    """True if `url` points at this computer. Anything that cannot be read counts as elsewhere."""
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if host in LOCAL_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False  # a name such as 127.0.0.1.example.org is not an address


def strictest_tlp(levels: Iterable[Any]) -> TLPLevel:
    """The strictest privacy level among `levels` (public if there are none)."""
    found = set()
    for lvl in levels:
        try:
            found.add(lvl if isinstance(lvl, TLPLevel) else TLPLevel(str(lvl)))
        except ValueError:
            found.add(TLPLevel.RED)  # an unknown label is treated as private, never as public
    for lvl in _STRICTNESS:
        if lvl in found:
            return lvl
    return TLPLevel.CLEAR


def check_place(tlp: Any, on_this_computer: bool, allowed: TLPLevel = TLPLevel.CLEAR) -> None:
    """Raise `ModelCallRefused` if input at level `tlp` must not be processed at this place.

    `allowed`: the most private level the researcher decided may go there.
    """
    level = strictest_tlp([tlp])
    if on_this_computer or _STRICTNESS.index(level) >= _STRICTNESS.index(allowed):
        return
    what = "private (TLP:RED)" if level == TLPLevel.RED else f"marked {level.value}"
    raise ModelCallRefused(
        f"These items are {what} and the chosen AI is not on this computer. Only public items "
        "(TLP:CLEAR) may go to an AI outside this computer, so nothing was sent."
    )


def check_privacy(tlp: Any, endpoint: str, cloud: bool = False) -> None:
    """`check_place` for an address. `cloud`: the model runs elsewhere although the address is local."""
    check_place(tlp, is_local_endpoint(endpoint) and not cloud)
