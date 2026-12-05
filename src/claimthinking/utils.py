"""Utility functions for encoding repair, quote normalization, YAML frontmatter, and hashing."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Tuple

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None


# Common UTF-8-interpreted-as-Latin-1 mojibake pairs observed in corpus migrations.
_MOJIBAKE_MAP = {
    "Ã¤": "ä",
    "Ã¶": "ö",
    "Ã¼": "ü",
    "Ã„": "Ä",
    "Ã–": "Ö",
    "Ãœ": "Ü",
    "ÃŸ": "ß",
    "Ã©": "é",
    "Ã¨": "è",
    "Ã ": "à",
    "Ã¡": "á",
    "Ã³": "ó",
    "Ã±": "ñ",
    "â€“": "–",
    "â€”": "—",
    "â€ž": "„",
    "â€œ": "“",
    "â€\x9d": "”",
    "â€™": "’",
    "â€˜": "‘",
    "Â±": "±",
    "Â°": "°",
    "Âµ": "µ",
}


def repair_mojibake(text: str) -> str:
    """Repair common UTF-8/Latin-1 double-encoding artifacts deterministically.

    First attempts round-trip Latin-1 -> UTF-8 recovery on suspicious runs, then
    applies known replacement pairs without altering clean UTF-8 text.
    """
    if not text:
        return text

    fixed = text
    # Try safe round-trip decode only if common mojibake marker bytes appear.
    if any(marker in fixed for marker in ("Ã", "â€", "Â±", "Â°", "Âµ")):
        try:
            candidate = fixed.encode("latin-1").decode("utf-8")
            if candidate:
                fixed = candidate
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass

    for broken, clean in _MOJIBAKE_MAP.items():
        if broken in fixed:
            fixed = fixed.replace(broken, clean)
    return fixed


def normalize_for_quote_match(text: str) -> str:
    """Normalize PDF line breaks, soft hyphens, and whitespace for verbatim matching.

    Preserves wording, punctuation, numbers, and symbols while collapsing PDF line-wrap
    hyphenation (`word-\\nnext` -> `wordnext`) and irregular spacing.
    """
    if not text:
        return ""
    cleaned = repair_mojibake(text)
    cleaned = cleaned.replace("\u00ad", "")  # soft hyphen
    # Rejoin end-of-line hyphenation when followed by a lowercase letter
    cleaned = re.sub(r"([A-Za-zÀ-ÖØ-öø-ÿ])-\s*\n\s*([a-zà-öø-ÿ])", r"\1\2", cleaned)
    # Normalize curly quotes/dashes to canonical ASCII equivalents for robust comparison
    cleaned = (
        cleaned.replace("“", '"')
        .replace("”", '"')
        .replace("„", '"')
        .replace("’", "'")
        .replace("‘", "'")
        .replace("–", "-")
        .replace("—", "-")
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def sha256_text(text: str) -> str:
    """Compute SHA-256 hex digest of normalized UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def parse_frontmatter(markdown_text: str) -> Tuple[Dict[str, Any], str]:
    """Parse YAML frontmatter (`--- ... ---`) and return (metadata_dict, body).

    Uses PyYAML when installed, with a deterministic stdlib fallback parser for
    simple key/list YAML blocks.
    """
    text = repair_mojibake(markdown_text)
    if not text.startswith("---"):
        return {}, text

    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.DOTALL)
    if not match:
        return {}, text

    raw_yaml, body = match.group(1), match.group(2)
    if yaml is not None:
        loaded = yaml.safe_load(raw_yaml) or {}
        if isinstance(loaded, dict):
            return loaded, body
    return _fallback_yaml_parse(raw_yaml), body


def _fallback_yaml_parse(raw_yaml: str) -> Dict[str, Any]:
    """Minimal deterministic YAML frontmatter parser when PyYAML is unavailable."""
    result: Dict[str, Any] = {}
    current_key: str = ""
    for line in raw_yaml.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_key:
            val = _coerce_scalar(stripped[2:].strip())
            existing = result.get(current_key)
            if not isinstance(existing, list):
                result[current_key] = []
            result[current_key].append(val)
            continue
        if ":" in line:
            key, _, rest = line.partition(":")
            key = key.strip()
            val_str = rest.strip()
            current_key = key
            if val_str == "":
                result[key] = []
            elif val_str.startswith("[") and val_str.endswith("]"):
                inner = val_str[1:-1].strip()
                result[key] = [
                    _coerce_scalar(item.strip()) for item in inner.split(",") if item.strip()
                ]
            else:
                result[key] = _coerce_scalar(val_str)
    return result


def _coerce_scalar(val: str) -> Any:
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    if re.fullmatch(r"-?\d+\.\d+", val):
        return float(val)
    return val


def dump_frontmatter(meta: Dict[str, Any], body: str) -> str:
    """Serialize metadata dictionary and Markdown body with YAML frontmatter."""
    if yaml is not None:
        yaml_block = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    else:  # pragma: no cover
        lines: List[str] = []
        for k, v in meta.items():
            if isinstance(v, list):
                lines.append(f"{k}:")
                for item in v:
                    lines.append(f"  - {item}")
            elif isinstance(v, bool):
                lines.append(f"{k}: {'true' if v else 'false'}")
            elif v is None:
                lines.append(f"{k}: null")
            else:
                s = str(v).replace('"', '\\"')
                lines.append(f'{k}: "{s}"')
        yaml_block = "\n".join(lines)
    clean_body = body.lstrip("\n")
    return f"---\n{yaml_block}\n---\n\n{clean_body}"


def extract_wikilinks(text: str) -> List[str]:
    """Extract Obsidian-compatible `[[TARGET]]` or `[[TARGET|Alias]]` identifiers."""
    matches = re.findall(r"\[\[([^\[\]|]+)(?:\|[^\[\]]+)?\]\]", text or "")
    seen: List[str] = []
    for item in matches:
        clean = item.strip()
        if clean and clean not in seen:
            seen.append(clean)
    return seen
