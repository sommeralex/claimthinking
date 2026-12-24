"""The only way to an AI place in the OpenAI format. The privacy check stands in front of every request.

Callers use the format of Ollama's `/api/chat` for the question and get the answer in it, so a feature
does not need to know which place the researcher chose.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, List

from .ollama_http import _RejectRedirect
from .places import Place, Route, key_for
from .privacy import is_local_endpoint


class PlaceFailed(Exception):
    """The place gave no usable answer. The message is a plain sentence without key or project text."""


def _open(request: urllib.request.Request, place: Place, timeout: float):
    key = key_for(place)
    if key:
        # Not a header that would follow a redirect; redirects are refused as well.
        request.add_unredirected_header("Authorization", f"Bearer {key}")
    # A proxy sees text and key of http requests, so those go directly. With https it sees the host only.
    direct = is_local_endpoint(place.address) or place.address.startswith("http://")
    handlers: List[Any] = [_RejectRedirect()] + ([urllib.request.ProxyHandler({})] if direct else [])
    return urllib.request.build_opener(*handlers).open(request, timeout=timeout)


def _read_json(request: urllib.request.Request, place: Place, timeout: float) -> Any:
    try:
        with _open(request, place, timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PlaceFailed(f"{place.name} sent an answer that is not readable.") from exc


def _explain(exc: Exception, place: Place, model: str) -> str:
    """Never repeats what the service wrote: that can hold the key or parts of the question."""
    code = getattr(exc, "code", None)
    if code in (401, 403):
        return f"{place.name} did not accept the access key. Check it in Settings."
    if code == 404:
        return f"{place.name} does not know the model '{model}' or the address is wrong. Check both in Settings."
    if code == 413:
        return f"The text is too long for {place.name}. Enter a smaller text length in Settings."
    if code == 429:
        return f"{place.name} takes no more requests at the moment (limit or credit used up). Try again later."
    if code and 300 <= code < 400:
        return f"{place.name} passes requests on to another address. Nothing was sent there. Check the address in Settings."
    if code:
        return f"{place.name} answered with an error (HTTP {code})."
    if isinstance(exc, TimeoutError) or "timed out" in str(exc):
        return f"{place.name} did not answer in time. Try again."
    return f"{place.name} is not reachable. Check the address in Settings and your connection."


def chat(route: Route, ollama_body: Dict[str, Any], tlp: Any, timeout: float) -> Dict[str, Any]:
    """Send a question and return the answer like Ollama's `/api/chat`. `tlp`: strictest level of the text."""
    place, options = route.place, ollama_body.get("options") or {}
    body: Dict[str, Any] = {
        "model": place.model, "messages": ollama_body["messages"], "stream": False,
        "max_tokens": options.get("num_predict", 1200), "temperature": options.get("temperature", 0.3),
    }
    if ollama_body.get("format") == "json":
        body["response_format"] = {"type": "json_object"}
    for _ in range(4):
        route.check_before_leaving(tlp)
        request = urllib.request.Request(
            f"{place.address}/chat/completions", data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            data = _read_json(request, place, timeout)
            break
        except urllib.error.HTTPError as exc:
            with exc:
                complaint = exc.read(4000).decode("utf-8", "replace") if exc.code in (400, 422) else ""
            if not _without_refused_setting(body, complaint):
                raise PlaceFailed(_explain(exc, place, place.model)) from None
        except OSError as exc:
            raise PlaceFailed(_explain(exc, place, place.model)) from None
    else:
        raise PlaceFailed(f"{place.name} does not accept the settings of this request.")
    try:
        choice = data["choices"][0]
        content = choice["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise PlaceFailed(f"{place.name} sent an answer in an unknown format.") from None
    if not isinstance(content, str):
        raise PlaceFailed(f"{place.name} sent an answer in an unknown format.")
    out: Dict[str, Any] = {
        "message": {"content": content},
        "done_reason": "length" if choice.get("finish_reason") == "length" else "stop",
    }
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    for theirs, ours in (("prompt_tokens", "prompt_eval_count"), ("completion_tokens", "eval_count")):
        if isinstance(usage.get(theirs), int):
            out[ours] = usage[theirs]
    return out


def _without_refused_setting(body: Dict[str, Any], complaint: str) -> bool:
    """Services differ in the settings they accept. Change the one that is named; False if none is."""
    if "max_completion_tokens" in complaint and "max_tokens" in body:
        body["max_completion_tokens"] = body.pop("max_tokens")
        return True
    for setting in ("temperature", "response_format"):
        if setting in complaint and setting in body:
            del body[setting]
            return True
    return False


def list_models(place: Place, timeout: float = 10) -> List[str]:
    """Ask the place for its models. Sends the key, but no text of a project."""
    try:
        data = _read_json(urllib.request.Request(f"{place.address}/models"), place, timeout)
        return sorted({str(m["id"]) for m in data["data"]})
    except urllib.error.HTTPError as exc:
        with exc:
            raise PlaceFailed(_explain(exc, place, place.model)) from None
    except OSError as exc:
        raise PlaceFailed(_explain(exc, place, place.model)) from None
    except (KeyError, TypeError):
        raise PlaceFailed(f"{place.name} answered, but not with a list of models. Check the address in Settings.") from None
