"""What the line at the top of the page says: where the data of this project is and goes (CT-B54).

Four questions are checked, and the least safe answer is shown: where the files lie, who can open the
app, where the AI computes, and which other programs may read the project. For the AI, the answer comes
from the same `Route` and the same check that send the request (`ollama_http.runs_on_this_computer`).

A check that fails says "not checked". It never counts as safe.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import mcp_access
from .ai_providers import DEFAULT_LOCAL_MODEL
from .collab import detect_runtime_environment
from .example_project import committed_files, is_example_project
from .labels import private_files
from .models import TLPLevel
from .ollama_http import ollama_request, runs_on_this_computer
from .places import Route, decision_for
from .privacy import is_local_endpoint
from .spaces import list_spaces

HERE, UNCHECKED, LEAVES, EXPOSED = "here", "unchecked", "leaves", "exposed"
_LEAST_SAFE_FIRST = [EXPOSED, LEAVES, UNCHECKED, HERE]

# Folder names of programs that copy their content to a server. Known names only, no guessing.
_SYNC_FOLDERS = {
    "dropbox": "Dropbox", "onedrive": "OneDrive", "google drive": "Google Drive", "googledrive": "Google Drive",
    "nextcloud": "Nextcloud", "owncloud": "ownCloud", "seafile": "Seafile", "pcloud": "pCloud", "pclouddrive": "pCloud",
    "icloud drive": "iCloud Drive", "iclouddrive": "iCloud Drive", "syncthing": "Syncthing", "sync": "a sync program",
}


def _answer(check: str, state: str, bar: str, fact: str) -> Dict[str, Any]:
    return {"check": check, "state": state, "bar": bar, "fact": fact}


def synced_by(folder: Path, home: Optional[Path] = None) -> Optional[str]:
    """The program that copies this folder to a server, "" if none is known. None: could not be checked."""
    home = (home or Path.home()).resolve()
    path = Path(folder).expanduser().resolve()
    parts = [p.lower() for p in path.parts]
    if home / "Library" / "Mobile Documents" in (path, *path.parents):
        return "iCloud Drive"
    storage = home / "Library" / "CloudStorage"
    if storage in path.parents:
        return path.relative_to(storage).parts[0].split("-", 1)[0]
    for part in parts:
        for name, program in _SYNC_FOLDERS.items():
            # "OneDrive - University", "Dropbox (Personal)", "Nextcloud2"
            if part == name or (name != "sync" and part.startswith(name) and not part[len(name)].isalpha()):
                return program
    for folder_name in ("Documents", "Desktop"):  # iCloud Drive can hold these two without a sign in the path
        if home / folder_name in (path, *path.parents) and sys.platform == "darwin":
            drive = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
            try:
                if folder_name in os.listdir(drive):
                    return "iCloud Drive"
            except FileNotFoundError:
                pass  # iCloud Drive is not in use
            except OSError:
                return None
    if str(path).startswith(("\\\\", "/Volumes/", "/net/", "/mnt/", "/media/")):
        return None  # a network drive or an external disk: nobody can tell from here
    return ""


def _storage(vault_dir: Path) -> Dict[str, Any]:
    private = [f for space in list_spaces(vault_dir) for f in private_files(Path(space["path"]))]
    program = synced_by(vault_dir)
    n = f"{len(private)} private item{'' if len(private) == 1 else 's'}"
    if program:
        if private:
            return _answer("storage", EXPOSED, f"{n} in a folder that {program} copies to its servers",
                           f"The project folder {vault_dir} is synced by {program}. Move it to a folder that is not synced.")
        return _answer("storage", LEAVES, f"Your files are copied to {program}", f"The project folder {vault_dir} is synced by {program}.")
    if program is None:
        return _answer("storage", UNCHECKED, "Not checked: where your project folder lies",
                       f"{vault_dir} may be a network drive, an external disk or a synced folder. This could not be checked.")
    if is_example_project(vault_dir):
        known = {(Path(vault_dir) / f).resolve() for f in committed_files(Path(vault_dir)) or []}
        added = [f for f in private if f.resolve() not in known]
        if added:
            return _answer("storage", EXPOSED, f"{len(added)} private item{'' if len(added) == 1 else 's'} in the example project",
                           "The example project lies in the program folder, next to public files, and could be published by mistake. Use a folder of your own.")
        return _answer("storage", HERE, "", "This is the example project. It holds no private items of yours.")
    return _answer("storage", HERE, "", f"Your files lie in {vault_dir}. No known sync program copies this folder.")


def _access(bound_host: str) -> Dict[str, Any]:
    if is_local_endpoint(f"http://[{bound_host}]" if ":" in bound_host else f"http://{bound_host}"):
        return _answer("access", HERE, "", "Only this computer can open the app.")
    if detect_runtime_environment()["in_docker"]:
        return _answer("access", UNCHECKED, "Not checked: who can open this app",
                       "The app runs in a container and cannot see who can reach it. Publish its port for 127.0.0.1 only.")
    return _answer("access", EXPOSED, "Everyone in your network can open this app",
                   "The app was started for the network and has no sign-in. Everyone who reaches it can read every item, also private ones.")


def ai_answer(route: Route, client: Any) -> Dict[str, Any]:
    """Where the AI computes. `leaves` goes into `Route.shown`, so the request knows what was shown."""
    place = route.place
    if not place.built_in:
        level = route.allowed()
        may = {"TLP:CLEAR": "Public items only", "TLP:GREEN": "Public items and items for collaborators",
               "TLP:AMBER": "Also items for your lab", "TLP:RED": "Everything, also private items"}[level.value]
        if place.kind == "this_computer":
            return _answer("ai", UNCHECKED, f"Asking AI sends text to {place.name}, a program on this computer",
                           f"{place.address}, model {place.model}. Claimthinking cannot see whether this program passes text on. It may get: {may.lower()}.")
        return _answer("ai", LEAVES, f"Asking AI sends text to {place.label}", f"{place.address}, model {place.model}. It may get: {may.lower()}.")
    if not is_local_endpoint(place.address):
        return _answer("ai", LEAVES, f"Asking AI sends public items to {place.name}",
                       f"{place.address}. Who runs this computer is not known here, so only public items go there.")
    model = route.model or DEFAULT_LOCAL_MODEL

    def describe() -> Dict[str, Any]:
        about = ollama_request(client, "POST", place.address, "/api/show", json={"model": model}, timeout=3)
        if about.status_code == 404:
            return {}
        about.raise_for_status()
        return about.json() or {}

    try:
        here = runs_on_this_computer(place.address, model, describe)
    except Exception as exc:  # the request itself fails in the same way and sends nothing
        if "Connect" in type(exc).__name__ and "Timeout" not in type(exc).__name__:
            return _answer("ai", HERE, "", "No AI is running, so nothing is sent.")
        return _answer("ai", UNCHECKED, "Not checked: where the AI computes", f"Ollama did not say where {model} runs. Nothing is sent until it does.")
    if here:
        return _answer("ai", HERE, "", f"Ollama on this computer, model {model}.")
    return _answer("ai", LEAVES, f"Asking AI sends public items to the servers behind the cloud model {model}",
                   f"Ollama passes text for {model} on to other servers. Only public items go there.")


def _programs(vault_dir: Path) -> Dict[str, Any]:
    more = [p for p in mcp_access.list_access(vault_dir) if p["level"] != TLPLevel.CLEAR.value]
    if not more:
        return _answer("programs", HERE, "", "Programs connected to this app (for example a code editor) get public items only.")
    names = ", ".join(f"{p['client']} (its AI runs: {p['place']})" for p in more)
    return _answer("programs", LEAVES, f"{more[0]['client']} may read more than public items", f"You allowed more than public items for: {names}.")


def data_path(vault_dir: Path, route: Route, bound_host: str, client: Any) -> Dict[str, Any]:
    """Everything the line and its details show. `shown` goes back to the server with every AI request."""

    def checked(name: str, check: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
        try:
            return check()
        except Exception as exc:
            return _answer(name, UNCHECKED, "Not checked: where your data goes", f"This check failed ({type(exc).__name__}).")

    checks: List[Dict[str, Any]] = [
        checked("storage", lambda: _storage(vault_dir)), checked("access", lambda: _access(bound_host)),
        checked("ai", lambda: ai_answer(route, client)), checked("programs", lambda: _programs(vault_dir)),
    ]
    state = next(s for s in _LEAST_SAFE_FIRST if any(c["state"] == s for c in checks))
    said = [c["bar"] for c in checks if c["state"] == state and c["bar"]]
    ai = checks[2]
    place = route.place
    return {
        "state": state,
        "text": "Everything on this computer" if state == HERE else said[0],
        "more": max(0, sum(c["state"] != HERE for c in checks) - 1),
        "checks": checks,
        "shown": route.shown(leaves=not place.built_in or ai["state"] == LEAVES),
        "place": {
            "id": place.id, "kind": place.kind, "name": place.name, "label": place.label, "model": route.model,
            "address": place.address, "operator": place.operator, "country": place.country, "stores": place.stores,
            "trains": place.trains, "built_in": place.built_in, "fingerprint": place.fingerprint,
            "allowed": route.allowed().value, "decision": decision_for(vault_dir, route.space_id, place),
        },
    }
