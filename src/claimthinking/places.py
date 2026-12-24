"""Where the AI of a project computes, and what may go there (CT-B22, CT-B84).

There are three kinds of places: this computer, a server of one's own or of the institute, and a named
cloud service. Without a choice, a project uses Ollama on this computer. Every other place speaks the
OpenAI format, which most servers and providers offer.

- Public items (`TLP:CLEAR`) may go to a place the researcher chose and was shown.
- Anything less public needs a recorded decision for this project and this place. It can be withdrawn
  and then counts from the next request on. It ends by itself when the place changes: a new address
  or a new operator is a new destination.
- `Route` is what the app shows and what it sends with. The page repeats what it showed
  (`Route.shown()`); if that is not where the text would go now, nothing is sent.

Places and keys lie outside the research folder, in files only this user can read. Keys never go to
the browser, into logs or into error messages.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import urllib.parse
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .collab import record_agent_event
from .models import TLPLevel
from .privacy import ModelCallRefused, check_place, is_local_endpoint, strictest_tlp
from .sessions import _atomic_write_json

CONFIG_DIR_ENV = "CLAIMTHINKING_CONFIG_DIR"
KEY_ENV_PREFIX = "CLAIMTHINKING_AI_KEY_"
BUILT_IN = "this-computer"
KINDS = ("this_computer", "own_server", "cloud")
ANSWERS = ("yes", "no", "unknown")
DEFAULT_OLLAMA = "http://localhost:11434"
_PROGRAM_ROOT = Path(__file__).resolve().parents[2]


class PlaceInputError(ValueError):
    """The entry is not complete. The message is a plain sentence for the researcher."""


@dataclass(frozen=True)
class Place:
    id: str
    kind: str
    name: str
    address: str
    model: str = ""  # "" for the built-in place: the model chosen in Ask AI
    operator: str = ""
    country: str = ""
    stores: str = "unknown"  # does the operator keep the text?
    trains: str = "unknown"  # does the operator train models on it?
    context_tokens: int = 32768

    @property
    def built_in(self) -> bool:
        return self.id == BUILT_IN

    @property
    def fingerprint(self) -> str:
        """Changes with everything that makes it another destination or changes its terms."""
        parts = [self.id, self.kind, self.address, self.model, self.operator, self.country, self.stores, self.trains]
        return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:20]

    @property
    def label(self) -> str:
        """The destination in words: name, operator, country."""
        about = ", ".join(x for x in (self.operator, self.country) if x and x != self.name)
        return f"{self.name} ({about})" if about else self.name


# ---------------------------------------------------------------- files

def config_dir() -> Path:
    raw = os.environ.get(CONFIG_DIR_ENV, "").strip()
    return Path(raw).expanduser() if raw else Path.home() / ".config" / "claimthinking"


def _read(path: Path) -> Dict[str, Any]:
    """An unreadable file means: no places, no keys, nothing allowed."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def _write_config(name: str, data: Dict[str, Any], vault_dir: Path) -> None:
    folder = config_dir()
    here = folder.resolve()
    for forbidden in (Path(vault_dir).resolve(), _PROGRAM_ROOT):
        if here == forbidden or forbidden in here.parents:
            raise PlaceInputError(f"Keys must not lie in the research folder or the program folder. Set {CONFIG_DIR_ENV} to another folder.")
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    tmp = folder / f"{name}.tmp"
    tmp.unlink(missing_ok=True)
    # Created with its final rights, so that no other user can read it for a moment.
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    tmp.replace(folder / name)


def _choices_file(vault_dir: Path) -> Path:
    return Path(vault_dir) / ".claimthinking" / "ai_places_chosen.json"


def _decisions_file(vault_dir: Path) -> Path:
    return Path(vault_dir) / ".claimthinking" / "ai_place_decisions.json"


# ---------------------------------------------------------------- places

def built_in_place() -> Place:
    """Ollama at `OLLAMA_BASE_URL`. If that is another computer, it is shown as such."""
    address = os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA).rstrip("/")
    if is_local_endpoint(address):
        return Place(BUILT_IN, "this_computer", "This computer", address, stores="no", trains="no")
    try:
        host = urllib.parse.urlsplit(address).hostname or address
    except ValueError:
        host = address
    return Place(BUILT_IN, "own_server", f"Ollama on {host}", address)


def list_places() -> List[Place]:
    places = [built_in_place()]
    for pid, raw in sorted(_read(config_dir() / "ai_places.json").items()):
        try:
            place = Place(id=pid, **{k: raw[k] for k in Place.__dataclass_fields__ if k != "id" and k in raw})
            _check_address(place.address, place.kind)
        except (TypeError, PlaceInputError):
            continue  # somebody edited the file by hand; an entry that is not valid is no place
        if pid != BUILT_IN and place.kind in KINDS:
            places.append(place)
    return places


def find_place(place_id: str) -> Optional[Place]:
    return next((p for p in list_places() if p.id == place_id), None)


def _check_address(address: str, kind: str) -> str:
    address = address.strip().rstrip("/")
    try:
        url = urllib.parse.urlsplit(address)
        host, _ = (url.hostname or "").lower(), url.port
    except ValueError:
        host = ""
    if not host or url.scheme not in ("http", "https") or url.username or url.password or url.query or url.fragment:
        raise PlaceInputError("Enter the address as the provider gives it, for example https://ai.example.org/v1, without a key in it.")
    here = is_local_endpoint(address)
    if kind == "this_computer" and not here:
        raise PlaceInputError("This address is not on this computer. Choose your own server or a cloud service.")
    if url.scheme == "http" and not (here or (kind == "own_server" and _in_local_network(host))):
        raise PlaceInputError("The address must start with https://. Without it, anyone on the way could read your text and the key.")
    return address


def _in_local_network(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return "." not in host or host.endswith((".local", ".lan", ".internal"))


def _clean(raw: Any, limit: int = 80) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(raw or ""))).strip()[:limit]


def save_place(vault_dir: Path, entry: Dict[str, Any], researcher: str) -> Place:
    kind, name = str(entry.get("kind") or ""), _clean(entry.get("name"))
    if kind not in KINDS:
        raise PlaceInputError("Choose where this AI computes.")
    if not name:
        raise PlaceInputError("Give this place a name, for example the name of the institute or the provider.")
    operator, country = _clean(entry.get("operator")), _clean(entry.get("country"))
    if kind != "this_computer" and not (operator and country):
        raise PlaceInputError("Say who runs this service and in which country. You will see it before anything is sent.")
    model = _clean(entry.get("model"), 160)
    if not model:
        raise PlaceInputError("Enter the name of the model, as this service calls it.")
    address = _check_address(str(entry.get("address") or ""), kind)
    try:
        context = min(1_000_000, max(4096, int(entry.get("context_tokens") or 32768)))
    except (TypeError, ValueError):
        raise PlaceInputError("The text length must be a number.") from None
    entries = _read(config_dir() / "ai_places.json")
    pid = str(entry.get("id") or "")
    if pid not in entries:
        base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "place"
        pid, n = base, 2
        while pid in entries or pid == BUILT_IN:
            pid, n = f"{base}-{n}", n + 1
    place = Place(
        pid, kind, name, address, model, operator, country,
        *(a if a in ANSWERS else "unknown" for a in (entry.get("stores"), entry.get("trains"))), context_tokens=context,
    )
    entries[pid] = {k: v for k, v in asdict(place).items() if k != "id"}
    _write_config("ai_places.json", entries, vault_dir)
    keys = _read(config_dir() / "ai_keys.json")
    key = str(entry.get("key") or "").strip()
    if key:
        if len(key) > 4096 or not all(33 <= ord(c) <= 126 for c in key):
            raise PlaceInputError("This access key is not valid. Copy it again without spaces.")
        keys[pid] = {"address": address, "key": key}
        _write_config("ai_keys.json", keys, vault_dir)
    elif entry.get("remove_key") is True or (keys.get(pid) or {}).get("address") not in (None, address):
        # A key belongs to one address. It must not go to another one because the address was edited.
        keys.pop(pid, None)
        _write_config("ai_keys.json", keys, vault_dir)
    record_agent_event(vault_dir, researcher, "ai_place_saved", f"{place.label}, model {model}", tlp="TLP:RED")
    return place


def delete_place(vault_dir: Path, place_id: str, researcher: str) -> None:
    for name in ("ai_keys.json", "ai_places.json"):
        entries = _read(config_dir() / name)
        if entries.pop(place_id, None) is not None:
            _write_config(name, entries, vault_dir)
    record_agent_event(vault_dir, researcher, "ai_place_deleted", place_id, tlp="TLP:RED")


def key_for(place: Place) -> str:
    """For the request only. Never return it to a page and never write it to a log."""
    from_env = os.environ.get(KEY_ENV_PREFIX + re.sub(r"[^A-Z0-9]", "_", place.id.upper()), "").strip()
    if from_env:
        return from_env
    saved = _read(config_dir() / "ai_keys.json").get(place.id) or {}
    return str(saved.get("key") or "") if saved.get("address") == place.address else ""


def choose_place(vault_dir: Path, space_id: str, place_id: str, researcher: str) -> Place:
    place = find_place(place_id)
    if place is None:
        raise PlaceInputError("This place does not exist any more. Choose another one.")
    choices = _read(_choices_file(vault_dir))
    choices[space_id] = {"place": place_id, "chosen_by": researcher or "researcher", "chosen_at": _now()}
    _atomic_write_json(_choices_file(vault_dir), choices)
    record_agent_event(vault_dir, researcher, "ai_place_chosen", f"[{space_id}] AI runs at: {place.label}", tlp="TLP:RED")
    return place


# ---------------------------------------------------------------- decisions

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def decide(vault_dir: Path, space_id: str, place_id: str, level: str, shown: str, researcher: str) -> None:
    """Record that items of this project up to `level` may go to this place. `TLP:CLEAR` withdraws it."""
    if level not in {lvl.value for lvl in TLPLevel}:
        raise PlaceInputError("Choose what may go there.")
    decisions = _read(_decisions_file(vault_dir))
    of_project = decisions.setdefault(space_id, {})
    if level == TLPLevel.CLEAR.value:
        if of_project.pop(place_id, None) is not None:
            _atomic_write_json(_decisions_file(vault_dir), decisions)
            record_agent_event(vault_dir, researcher, "ai_place_withdrawn", f"[{space_id}] Only public items may go to {place_id}", tlp="TLP:RED")
        return
    place = find_place(place_id)
    if place is None or place.built_in:
        raise PlaceInputError("Add this server under Settings first, with who runs it and where. Then you can allow more for it.")
    if shown != place.fingerprint:
        raise PlaceInputError("The details of this place have changed. Read them again before you decide.")
    of_project[place_id] = {
        "level": level, "fingerprint": place.fingerprint, "allowed_by": researcher or "researcher", "allowed_at": _now(),
        "terms_shown": {k: getattr(place, k) for k in ("name", "kind", "address", "model", "operator", "country", "stores", "trains")},
    }
    _atomic_write_json(_decisions_file(vault_dir), decisions)
    record_agent_event(
        vault_dir, researcher, "ai_place_allowed",
        f"[{space_id}] Items up to {level} may go to {place.label}, model {place.model}. "
        f"Keeps text: {place.stores}. Trains on it: {place.trains}.", tlp="TLP:RED",
    )


def decision_for(vault_dir: Path, space_id: str, place: Place) -> Dict[str, Any]:
    found = (_read(_decisions_file(vault_dir)).get(space_id) or {}).get(place.id)
    return found if isinstance(found, dict) and found.get("fingerprint") == place.fingerprint else {}


def list_decisions(vault_dir: Path) -> List[Dict[str, Any]]:
    """Every decision, also those that ended because the place changed (`in_force`)."""
    out = []
    places = {p.id: p for p in list_places()}
    for space_id, of_project in sorted(_read(_decisions_file(vault_dir)).items()):
        for pid, d in sorted(of_project.items()):
            if isinstance(d, dict):
                place = places.get(pid)
                out.append({
                    "space_id": space_id, "place_id": pid, "level": d.get("level", ""), "allowed_by": d.get("allowed_by", ""),
                    "allowed_at": d.get("allowed_at", ""), "place": (d.get("terms_shown") or {}).get("name", pid),
                    "in_force": bool(place and place.fingerprint == d.get("fingerprint")),
                })
    return out


# ---------------------------------------------------------------- the way a request takes

@dataclass(frozen=True)
class Route:
    """The place and the model of one request. `seen` is what the page had shown the researcher."""

    place: Place
    model: str = ""
    vault_dir: Optional[Path] = None
    space_id: str = "default"
    seen: Optional[str] = None
    decisions_count: bool = True  # False where nobody can say which project the text belongs to

    def shown(self, leaves: bool = True) -> str:
        """A short sign for what the page shows: this place, this model, and whether text leaves this computer."""
        return hashlib.sha256(f"{self.place.fingerprint}|{self.model}|{leaves}".encode("utf-8")).hexdigest()[:20]

    def allowed(self) -> TLPLevel:
        """The most private level that may go there. Read anew for every request, so a withdrawal counts at once."""
        if self.place.built_in or self.vault_dir is None or not self.decisions_count:
            return TLPLevel.CLEAR
        now = find_place(self.place.id)
        if now is None or now.fingerprint != self.place.fingerprint:
            return TLPLevel.CLEAR
        raw = decision_for(self.vault_dir, self.space_id, now).get("level")
        return next((lvl for lvl in TLPLevel if lvl.value == raw), TLPLevel.CLEAR)

    def check_before_leaving(self, tlp: Any) -> None:
        """The check for text that is not processed on this computer. Called right before it is sent."""
        try:
            check_place(tlp, False, self.allowed())
        except ModelCallRefused as exc:
            if self.place.built_in or not self.decisions_count:
                raise
            level = strictest_tlp([tlp])
            raise ModelCallRefused(
                f"This would send {_WORDS[level]} to {self.place.label}. You have not allowed that for this project, "
                "so nothing was sent.", code="decision_needed", level=level,
            ) from exc
        if self.seen != self.shown():
            raise ModelCallRefused(
                f"The page had not shown that this goes to {'another computer' if self.place.kind == 'this_computer' else self.place.label}. "
                "Nothing was sent. Check the line at the top and try again.", code="place_changed",
            )

    def check_early(self, tlp: Any) -> None:
        """The same answer before the work of building a prompt. It never replaces the check at sending."""
        if self.place.built_in:
            check_place(tlp, is_local_endpoint(self.place.address))
        else:
            self.check_before_leaving(tlp)

    def without_decisions(self) -> "Route":
        return replace(self, decisions_count=False)


_WORDS = {
    TLPLevel.RED: "private items", TLPLevel.AMBER: "items for your lab only",
    TLPLevel.GREEN: "items for collaborators only", TLPLevel.CLEAR: "public items",
}


def current_route(vault_dir: Path, space_id: str, model: str = "", seen: Optional[str] = None) -> Route:
    """Where the AI requests of this project go. The page shows it and the request uses it."""
    chosen = (_read(_choices_file(vault_dir)).get(space_id) or {}).get("place") or BUILT_IN
    place = find_place(str(chosen)) or built_in_place()  # a deleted place: back to this computer, and shown as such
    return Route(place, model if place.built_in else place.model, Path(vault_dir), space_id, seen)
