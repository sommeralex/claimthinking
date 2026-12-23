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
import logging
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .models import TLPLevel
from .ollama_http import open_ollama_request_and_place
from .privacy import ModelCallRefused, check_privacy, is_local_endpoint, strictest_tlp  # noqa: F401 (used by callers)

log = logging.getLogger("claimthinking.ai")

DEFAULT_OLLAMA = "http://localhost:11434"
DEFAULT_LOCAL_MODEL = "qwen4:35b-a3b"
CUT_OFF_NOTE = "\n\n[This answer was cut off at the length limit and is not complete.]"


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
        raise ModelAnswerUnusable(
            "empty", ["The local AI sent an empty answer. Try again or choose another model."],
            model, round(time.monotonic() - started, 1),
        )
    usage = {k: data[k] for k in ("prompt_eval_count", "eval_count") if k in data}
    return ModelReply(
        text=text,
        provider="ollama",
        model=model,
        endpoint_is_local=bool(on_this_computer),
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
        reply: Optional[ModelReply] = None
        try:
            reply = asker(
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
            event.update(provider="ollama", endpoint_is_local=reply.endpoint_is_local if reply else None,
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
