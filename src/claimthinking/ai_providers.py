"""One way to ask a language model, with the privacy check in front of every call.

Every feature that asks a model for text (combining hypotheses today; more later) goes through
`ask_model()`. It refuses before anything leaves the process when the privacy level of the input
does not allow the chosen place. The rule is in `privacy.py`; `ollama_http.py` applies it to every
request, also to those that do not go through `ask_model()`.

Today the only provider is a local Ollama server. Cloud providers with the researcher's own key
(CT-B22) plug in behind the same function, so callers never change.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List

from .models import TLPLevel
from .ollama_http import open_ollama_request_and_place
from .privacy import ModelCallRefused, check_privacy, is_local_endpoint, strictest_tlp  # noqa: F401 (used by callers)

DEFAULT_OLLAMA = "http://localhost:11434"
DEFAULT_LOCAL_MODEL = "qwen4:35b-a3b"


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


def ollama_endpoint() -> str:
    return os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA).rstrip("/")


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
        resp, on_this_computer = open_ollama_request_and_place(req, endpoint, timeout, tlp)
        with resp:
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
        endpoint_is_local=bool(on_this_computer),
        seconds=round(time.monotonic() - started, 1),
        usage=usage,
    )
