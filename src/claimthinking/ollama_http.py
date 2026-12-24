"""The only way to Ollama. Every request that carries text passes the privacy check here.

`ollama_request` (for `requests`) and `open_ollama_request` (for `urllib`) need the privacy level of
the text for every path that is not in `_NO_TEXT_PATHS`. Without a level, nothing is sent.

"On this computer" is checked, not assumed from the address: Ollama forwards the text of its cloud
models to its own servers, and proxies or redirects would carry it away as well.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from .privacy import check_place, is_local_endpoint

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_NO_TEXT_PATHS = {"/api/tags", "/api/ps", "/api/show", "/api/version"}
_DIRECT = {"http": None, "https": None, "all": None}  # no proxy, whatever the environment says
_credential: tuple[str, str] = ("", "")

_runs_here: Dict[Tuple[str, str], float] = {}  # (address, model) -> valid until
_RUNS_HERE_SECONDS = 30


def accepts_local_key(endpoint: str) -> bool:
    try:
        url = urllib.parse.urlsplit(endpoint)
        return (
            url.scheme in {"http", "https"} and url.hostname in _LOOPBACK and
            url.port != 0 and url.username is None and url.password is None and
            url.path in {"", "/"} and not url.query and not url.fragment
        )
    except ValueError:
        return False


def current_key(endpoint: str) -> str:
    address, key = _credential
    return key if address == endpoint else ""


def set_local_key(endpoint: str, key: str) -> None:
    """Keep the credential in this process only, bound to the exact endpoint."""
    global _credential
    if not accepts_local_key(endpoint):
        raise ValueError("An access key requires a local Ollama address.")
    _credential = (endpoint, key)


def runs_on_this_computer(endpoint: str, model: str, describe: Callable[[], Dict[str, Any]]) -> bool:
    """Is the text processed here? `describe` asks Ollama about the model (`/api/show`).

    An error of `describe` is passed on: then nobody knows where the model runs, and nothing is sent.
    """
    if not is_local_endpoint(endpoint):
        return False
    if model.endswith((":cloud", "-cloud")):
        return False
    if _runs_here.get((endpoint, model), 0.0) > time.monotonic():
        return True
    about = describe()
    if about.get("remote_host") or about.get("remote_model"):
        return False
    _runs_here[(endpoint, model)] = time.monotonic() + _RUNS_HERE_SECONDS
    return True


def _check(tlp: Any, here: bool, route: Any) -> None:
    if here or route is None:
        check_place(tlp, here)
    else:
        route.check_before_leaving(tlp)


def _need_level(path: str, tlp: Any) -> None:
    if tlp is None:
        raise ValueError(f"{path} carries text: pass the privacy level of that text as `tlp`.")


def ollama_request(client, method: str, endpoint: str, path: str, *, key: str | None = None, tlp: Any = None, route: Any = None, **kwargs):
    """Send a request with `client` (the `requests` module). `tlp`: the strictest level of the text.

    `route` (`places.Route`): then text only leaves this computer if the page had shown that it does.
    """
    endpoint = endpoint.rstrip("/")
    if path not in _NO_TEXT_PATHS:
        _need_level(path, tlp)
        model = str((kwargs.get("json") or {}).get("model") or "")

        def describe() -> Dict[str, Any]:
            about = _send(client, "POST", endpoint, "/api/show", key, json={"model": model}, timeout=5)
            if about.status_code == 404:
                return {}  # not installed: the request itself will say so
            about.raise_for_status()
            return about.json() or {}

        _check(tlp, runs_on_this_computer(endpoint, model, describe), route)
    return _send(client, method, endpoint, path, key, **kwargs)


def _send(client, method: str, endpoint: str, path: str, key: str | None, **kwargs):
    key = current_key(endpoint) if key is None else key
    url = f"{endpoint}{path}"
    if key and not accepts_local_key(endpoint):
        raise ValueError("An access key requires a local Ollama address.")
    if not is_local_endpoint(endpoint):
        return getattr(client, method.lower())(url, **kwargs)
    if key:
        with client.Session() as session:
            session.trust_env = False
            response = session.request(
                method, url, headers={"Authorization": f"Bearer {key}"}, allow_redirects=False, **kwargs
            )
    else:
        response = getattr(client, method.lower())(url, allow_redirects=False, proxies=dict(_DIRECT), **kwargs)
    if 300 <= response.status_code < 400:
        response.close()
        raise client.exceptions.RequestException("The local Ollama service returned a redirect.")
    return response


class _RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def open_ollama_request(request: urllib.request.Request, endpoint: str, timeout: float, tlp: Any = None):
    """Send a prepared `urllib` request to `endpoint`. `tlp`: the strictest level of the text."""
    return open_ollama_request_and_place(request, endpoint, timeout, tlp)[0]


def open_ollama_request_and_place(
    request: urllib.request.Request, endpoint: str, timeout: float, tlp: Any, route: Any = None
) -> Tuple[Any, Optional[bool]]:
    """Also says whether the text was processed on this computer (None for a request without text)."""
    if not request.full_url.startswith(f"{endpoint}/"):
        raise ValueError("The request goes to another address than the one that was checked.")
    path = request.full_url[len(endpoint):]
    here: Optional[bool] = None
    if path not in _NO_TEXT_PATHS:
        _need_level(path, tlp)
        model = str(json.loads(request.data or b"{}").get("model") or "")

        def describe() -> Dict[str, Any]:
            ask = urllib.request.Request(
                f"{endpoint}/api/show", data=json.dumps({"model": model}).encode("utf-8"),
                headers={"Content-Type": "application/json"}, method="POST",
            )
            try:
                with _open(ask, endpoint, 5) as resp:
                    return json.loads(resp.read().decode("utf-8")) or {}
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return {}  # not installed: the request itself will say so
                raise

        here = runs_on_this_computer(endpoint, model, describe)
        _check(tlp, here, route)
    return _open(request, endpoint, timeout), here


def _open(request: urllib.request.Request, endpoint: str, timeout: float):
    key = current_key(endpoint)
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    if not is_local_endpoint(endpoint):
        return urllib.request.urlopen(request, timeout=timeout)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _RejectRedirect())
    return opener.open(request, timeout=timeout)
