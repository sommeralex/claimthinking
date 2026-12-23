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
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .models import TLPLevel
from .ollama_http import open_ollama_request

log = logging.getLogger("claimthinking.ai")

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
DEFAULT_OLLAMA = "http://localhost:11434"
DEFAULT_LOCAL_MODEL = "qwen4:35b-a3b"
CUT_OFF_NOTE = "\n\n[This answer was cut off at the length limit and is not complete.]"

# Strictest first: the level of a combined input is the strictest level among its parts.
_STRICTNESS = [TLPLevel.RED, TLPLevel.AMBER, TLPLevel.GREEN, TLPLevel.CLEAR]


class ModelCallRefused(Exception):
    """The privacy level of the input does not allow this endpoint. Nothing was sent."""


class ModelCallFailed(Exception):
    """The model could not be reached or gave no usable answer."""


class ModelAnswerUnusable(ModelCallFailed):
    """The model answered, but the answer is cut off, unreadable or incomplete.

    `reason` is a fixed code and `problems` name fields only, so both may be logged: they never
    contain text from the model or from the project.
    """

    def __init__(self, reason: str, problems: List[str], model: str = "", seconds: float = 0.0):
        super().__init__(" ".join(problems))
        self.reason = reason
        self.problems = problems
        self.model = model
        self.seconds = seconds


@dataclass
class ModelReply:
    text: str
    provider: str
    model: str
    endpoint_is_local: bool
    seconds: float
    usage: Dict[str, Any] = field(default_factory=dict)
    truncated: bool = False  # stopped at the length limit; never read such an answer as complete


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
        raise ModelAnswerUnusable(
            "empty", ["The local AI sent an empty answer. Try again or choose another model."],
            model, round(time.monotonic() - started, 1),
        )
    usage = {k: data[k] for k in ("prompt_eval_count", "eval_count") if k in data}
    return ModelReply(
        text=text,
        provider="ollama",
        model=model,
        endpoint_is_local=is_local_endpoint(endpoint),
        seconds=round(time.monotonic() - started, 1),
        usage=usage,
        truncated=data.get("done_reason") == "length",
    )


# ---------------------------------------------------------------- answers in JSON

def _no_constants(name: str) -> Any:
    raise ValueError(f"{name} is not JSON")


_DECODER = json.JSONDecoder(parse_constant=_no_constants)


def read_json_answer(text: str) -> Any:
    """Read the one JSON value in a model answer, with or without text or a code fence around it.

    Nothing is repaired or completed. An answer that breaks off, or that contains two different
    values, raises `ModelAnswerUnusable`: picking a fragment would look like a complete answer.
    """
    raw = (text or "").strip()
    try:
        return _DECODER.decode(raw)
    except ValueError:
        pass
    found: List[Any] = []
    pos = 0
    while True:
        start = re.compile(r"[{\[]").search(raw, pos)
        if not start:
            break
        try:
            value, pos = _DECODER.raw_decode(raw, start.start())
        except ValueError:
            # "[C-003]" in a sentence is fine; a broken object, or list of objects, is not.
            if raw[start.start()] == "{" or re.match(r"\[\s*\{", raw[start.start():]):
                raise ModelAnswerUnusable("invalid_json", ["The answer is not complete, valid JSON."]) from None
            pos = start.end()
            continue
        if isinstance(value, dict) or (isinstance(value, list) and any(isinstance(v, dict) for v in value)):
            if value not in found:
                found.append(value)
    if not found:
        raise ModelAnswerUnusable("no_json", ["The answer contains no JSON."])
    if len(found) > 1:
        raise ModelAnswerUnusable("ambiguous_json", ["The answer contains several different JSON values."])
    log.warning("llm_json_sanitized %s", json.dumps({"answer_length": len(raw)}))
    return found[0]


def ask_model_json(
    messages: List[Dict[str, str]],
    tlp: TLPLevel,
    find_problems: Callable[[Any], List[str]],
    model: str = "",
    max_tokens: int = 1200,
    asker: Any = None,
    **kwargs: Any,
) -> Tuple[Any, ModelReply]:
    """Ask for JSON and return it only when it is complete and `find_problems` finds nothing.

    An unusable answer is asked for once more, with the reason, and never a third time. Both
    attempts go through `ask_model()`, so the privacy check stands in front of each of them.
    `ModelReply.seconds` covers both attempts and `usage["attempts"]` says how many there were.
    """
    asker = asker or ask_model
    asked = model or DEFAULT_LOCAL_MODEL
    attempt_messages, seconds = messages, 0.0
    for attempt in (1, 2):
        try:
            reply: ModelReply = asker(
                attempt_messages, tlp=tlp, model=model, max_tokens=max_tokens * attempt, json_output=True, **kwargs
            )
            seconds += reply.seconds
            if reply.truncated:
                raise ModelAnswerUnusable("truncated", ["The answer was cut off at the length limit."])
            data = read_json_answer(reply.text)
            problems = find_problems(data)
            if problems:
                raise ModelAnswerUnusable("schema_mismatch", problems)
        except ModelAnswerUnusable as exc:
            seconds += exc.seconds
            event = {"model": asked, "attempt": attempt, "reason": exc.reason, "problems": exc.problems}
            if attempt == 2:
                log.error("llm_json_failed_after_retry %s", json.dumps(event))
                raise ModelAnswerUnusable(exc.reason, exc.problems, asked, round(seconds, 1)) from None
            # A local model costs time, not money: the estimate is what the second attempt may write.
            event.update(provider="ollama", endpoint_is_local=is_local_endpoint(ollama_endpoint()),
                         estimated_extra_tokens=max_tokens * 2, estimated_extra_cost=0)
            log.warning("llm_json_retry_triggered %s", json.dumps(event))
            attempt_messages = messages + [{
                "role": "user",
                "content": "Your last answer could not be used: " + " ".join(exc.problems)
                + " Answer again, short and complete, with JSON only, in the form described above.",
            }]
            continue
        reply.seconds = round(seconds, 1)
        reply.usage["attempts"] = attempt
        return data, reply
    raise AssertionError("unreachable")
