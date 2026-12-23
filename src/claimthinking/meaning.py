"""Search by meaning with a small language model on this computer (CT-B60).

A word index finds only shared words; a German question about the "Lichtschwerpunkt" misses the
English page about the "photocenter". A local embedding model turns a question and every passage
into numbers that lie close together when the meaning is close.

- Only a model on this computer is used. Texts of any privacy level are indexed, so an Ollama
  address on another computer means: search by words, and say why.
- Never a silent fallback: `find_meaning_model()` always gives a reason when there is no model.
- One model is supported, because the relevance limit below was measured for this model only.
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .ai_providers import ollama_endpoint
from .models import TLPLevel
from .ollama_http import open_ollama_request
from .privacy import is_local_endpoint

MEANING_MODEL = "paraphrase-multilingual"
SWITCH_ENV = "CLAIMTHINKING_SEARCH_AI"  # "off": never use the model

# Below this similarity a passage does not count as found. Measured 2026-12-22 with the model tag
# above (digest ba13c2e06707) on the two demo projects: the best passage scored 0.36 to 0.74 for 19
# questions the documents deal with, and at most 0.32 for 15 unrelated ones.
MIN_RELEVANCE = 0.35

# The model reads 128 tokens, about 400 characters; anything after that would be ignored.
PASSAGE_CHARS = 400
BATCH = 32


class MeaningUnavailable(RuntimeError):
    """The model gave no usable answer. The message is a plain sentence for the researcher."""


@dataclass(frozen=True)
class MeaningModel:
    endpoint: str
    tag: str
    digest: str
    min_relevance: float = MIN_RELEVANCE

    @property
    def model_name(self) -> str:
        """Stored with every vector: vectors of different models or versions cannot be compared."""
        return f"ollama:{self.tag}@{self.digest[:12]}"

    @property
    def label(self) -> str:
        return self.tag.split(":", 1)[0]

    def embed_many(self, texts: Sequence[str]) -> List[List[float]]:
        """Unit-length vectors, one per text."""
        out: List[List[float]] = []
        for start in range(0, len(texts), BATCH):
            batch = list(texts[start : start + BATCH])
            body = json.dumps({"model": self.tag, "input": batch, "truncate": True}).encode("utf-8")
            req = urllib.request.Request(
                f"{self.endpoint}/api/embed", data=body, headers={"Content-Type": "application/json"}, method="POST"
            )
            try:
                # Search by meaning reads every document, so its texts always count as private.
                with open_ollama_request(req, self.endpoint, 60, tlp=TLPLevel.RED) as resp:
                    vectors = json.loads(resp.read().decode("utf-8")).get("embeddings") or []
            except (OSError, ValueError) as exc:  # URLError and HTTPError are OSErrors
                raise MeaningUnavailable("The local AI stopped answering while it prepared the search by meaning.") from exc
            if len(vectors) != len(batch) or not all(vectors):
                raise MeaningUnavailable("The local AI sent an answer the search by meaning cannot use.")
            for vec in vectors:
                norm = math.sqrt(sum(v * v for v in vec)) or 1.0
                out.append([v / norm for v in vec])
        return out


_cache: Tuple[float, tuple, Tuple[Optional[MeaningModel], str]] = (0.0, (), (None, ""))
_cache_lock = threading.Lock()


def find_meaning_model() -> Tuple[Optional[MeaningModel], str]:
    """The installed model, or None and the reason in plain words. Never loads or downloads anything."""
    global _cache
    key = (ollama_endpoint(), os.environ.get(SWITCH_ENV, ""))
    with _cache_lock:
        until, cached_key, found = _cache
        if cached_key == key and time.monotonic() < until:
            return found
        found = _look_for_model(*key)
        _cache = (time.monotonic() + (30 if found[0] else 5), key, found)
        return found


def _look_for_model(endpoint: str, switch: str) -> Tuple[Optional[MeaningModel], str]:
    if switch.strip().lower() == "off":
        return None, f"Search by meaning is switched off ({SWITCH_ENV}=off)."
    if not is_local_endpoint(endpoint):
        return None, "The local AI address points to another computer, so your texts were not sent there."
    try:
        with open_ollama_request(urllib.request.Request(f"{endpoint}/api/tags"), endpoint, 3) as resp:
            models = json.loads(resp.read().decode("utf-8")).get("models") or []
    except (OSError, ValueError):
        return None, "The local AI (Ollama) is not running."
    for entry in models:
        tag = str(entry.get("name") or "")
        if tag.split(":", 1)[0] == MEANING_MODEL and entry.get("digest"):
            return MeaningModel(endpoint, tag, str(entry["digest"])), ""
    return None, (
        "The small language model for search by meaning is not installed. "
        f"Install it once (about 560 MB): ollama pull {MEANING_MODEL}"
    )


def split_passages(text: str, size: int = PASSAGE_CHARS) -> List[str]:
    """Word-for-word pieces of whole sentences, at most `size` characters each.

    A short rest at the end is widened backwards: a passage of a few words is close to almost any
    question and would be "found" for no reason.
    """
    sentences: List[Tuple[int, int]] = []
    for match in re.finditer(r"\S.*?(?:[.!?;:](?=\s)|\Z)", text, re.S):
        start, end = match.span()
        while end - start > size:
            cut = text.rfind(" ", start + 1, start + size)
            cut = cut if cut > start else start + size
            sentences.append((start, cut))
            start = cut
            while start < end and text[start].isspace():
                start += 1
        if end > start:
            sentences.append((start, end))
    groups: List[List[int]] = []  # [first sentence, last sentence]
    for i, (_, end) in enumerate(sentences):
        if groups and end - sentences[groups[-1][0]][0] <= size:
            groups[-1][1] = i
        else:
            groups.append([i, i])
    if len(groups) > 1:
        last = groups[-1]
        while last[0] > 0 and sentences[last[1]][1] - sentences[last[0] - 1][0] <= size:
            last[0] -= 1
    return [text[sentences[a][0] : sentences[b][1]].rstrip() for a, b in groups]
