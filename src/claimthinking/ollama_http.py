"""Transport for an explicitly authenticated Ollama service on loopback."""

from __future__ import annotations

import urllib.parse
import urllib.request

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_credential: tuple[str, str] = ("", "")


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


def ollama_request(client, method: str, endpoint: str, path: str, *, key: str | None = None, **kwargs):
    endpoint = endpoint.rstrip("/")
    key = current_key(endpoint) if key is None else key
    url = f"{endpoint}{path}"
    if not key:
        return getattr(client, method.lower())(url, **kwargs)
    if not accepts_local_key(endpoint):
        raise ValueError("An access key requires a local Ollama address.")
    with client.Session() as session:
        session.trust_env = False
        response = session.request(
            method, url, headers={"Authorization": f"Bearer {key}"}, allow_redirects=False, **kwargs
        )
    if 300 <= response.status_code < 400:
        response.close()
        raise client.exceptions.RequestException("The local Ollama service returned a redirect.")
    return response


class _RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def open_ollama_request(request: urllib.request.Request, endpoint: str, timeout: float):
    key = current_key(endpoint)
    if not key:
        return urllib.request.urlopen(request, timeout=timeout)
    request.add_header("Authorization", f"Bearer {key}")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _RejectRedirect())
    return opener.open(request, timeout=timeout)
