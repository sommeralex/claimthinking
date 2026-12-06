"""One way to ask a language model, with the privacy check in front of every call.

Every feature that asks a model for text (combining hypotheses today; more later) goes through
`ask_model()`. It refuses before anything leaves the process when the privacy level of the input
does not allow the chosen endpoint (CLAUDE.md §2.4):

- `TLP:RED` (private) only goes to a model on this computer.
- Only `TLP:CLEAR` (public) may go to a cloud model.

Today the only provider is a local Ollama server. Cloud providers with the researcher's own key
(CT-B22) plug in behind the same function, so callers never change.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from .models import TLPLevel
from .ollama_http import open_ollama_request

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
DEFAULT_OLLAMA = "http://localhost:11434"
DEFAULT_LOCAL_MODEL = "qwen4:35b-a3b"

# Strictest first: the level of a combined input is the strictest level among its parts.
_STRICTNESS = [TLPLevel.RED, TLPLevel.AMBER, TLPLevel.GREEN, TLPLevel.CLEAR]


class ModelCallRefused(Exception):
    """The privacy level of the input does not allow this endpoint. Nothing was sent."""


class ModelCallFailed(Exception):
    """The model could not be reached or gave no usable answer."""


@dataclass
class ModelReply:
    text: str
    provider: str
    model: str
    endpoint_is_local: bool
    seconds: float
    usage: Dict[str, Any] = field(default_factory=dict)


def is_local_endpoint(url: str) -> bool:
    """True if `url` points at this computer (private items may only be processed there)."""
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    return host in LOCAL_HOSTS or host.startswith("127.")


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


def ollama_endpoint() -> str:
    return os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA).rstrip("/")


def check_privacy(tlp: TLPLevel, endpoint: str, cloud: bool = False) -> None:
    """Raise `ModelCallRefused` if input at level `tlp` must not go to `endpoint`."""
    local = is_local_endpoint(endpoint) and not cloud
    if tlp == TLPLevel.RED and not local:
        raise ModelCallRefused(
            "These items are private (TLP:RED). Private items are only processed by an AI on this "
            "computer, and the configured AI is not on this computer."
        )
    if not local and not tlp.allows_cloud_llm:
        raise ModelCallRefused(
            f"These items are marked {tlp.value}. Only public items (TLP:CLEAR) may go to an AI "
            "outside this computer."
        )


def ask_model(
    messages: List[Dict[str, str]],
    tlp: TLPLevel,
    model: str = "",
    max_tokens: int = 1200,
    temperature: float = 0.3,
    json_output: bool = False,
    timeout: float = 240.0,
) -> ModelReply:
    """Ask the configured model; refuse before sending if the privacy level does not allow it."""
    endpoint = ollama_endpoint()
    check_privacy(tlp, endpoint)
    model = model or DEFAULT_LOCAL_MODEL
    body: Dict[str, Any] = {
        "model": model,
        "stream": False,
        "think": False,
        "keep_alive": "10m",
        "options": {"temperature": temperature, "num_predict": max_tokens},
        "messages": messages,
    }
    if json_output:
        body["format"] = "json"
    req = urllib.request.Request(
        f"{endpoint}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.monotonic()
    try:
        with open_ollama_request(req, endpoint, timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:200]
        if exc.code == 404 and "not found" in detail.lower():
            raise ModelCallFailed(
                f"The local AI does not have the model '{model}'. Install it in Settings → Local AI "
                f"or run: ollama pull {model}"
            ) from exc
        raise ModelCallFailed(f"The local AI answered with an error ({exc.code}): {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ModelCallFailed(
            f"The local AI is not reachable at {endpoint}. Start it (Settings → Local AI) and try again."
        ) from exc
    except json.JSONDecodeError as exc:
        raise ModelCallFailed("The local AI sent an answer that is not readable.") from exc
    text = ((data.get("message") or {}).get("content") or "").strip()
    if not text:
        raise ModelCallFailed("The local AI sent an empty answer. Try again or choose another model.")
    usage = {k: data[k] for k in ("prompt_eval_count", "eval_count") if k in data}
    return ModelReply(
        text=text,
        provider="ollama",
        model=model,
        endpoint_is_local=is_local_endpoint(endpoint),
        seconds=round(time.monotonic() - started, 1),
        usage=usage,
    )
