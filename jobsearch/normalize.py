"""Normalize company and role names so the same employer matches itself."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

# Legal-form tokens that carry no identity. Order does not matter — every
# token is checked individually after tokenization.
_LEGAL_SUFFIXES = frozenset(
    {
        "gmbh", "mbh", "ag", "se", "kg", "kgaa", "ug", "ohg", "gbr",
        "ev", "eg", "ltd", "limited", "plc", "inc", "llc", "lp", "llp",
        "bv", "nv", "sa", "sas", "sarl", "srl", "spa", "oy", "ab", "as",
        "aps", "co", "corp", "corporation", "company", "holding", "group",
        "gruppe", "and",
    }
)

_UMLAUT_MAP = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"}
)


def _fold(text: str) -> str:
    """Lowercase, expand German umlauts, strip remaining diacritics."""
    text = text.translate(_UMLAUT_MAP).lower()
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _tokens(text: str) -> list[str]:
    text = _fold(text).replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return [t for t in text.split() if t]


def normalize_company(name: str) -> str:
    """Fold case/diacritics/punctuation and drop legal-form suffixes."""
    tokens = _tokens(name)
    kept = [t for t in tokens if t not in _LEGAL_SUFFIXES]
    # A name made entirely of suffix words (e.g. "AG") keeps its tokens,
    # otherwise it would normalize to the empty string and match everything.
    return " ".join(kept or tokens)


def normalize_role(role: str) -> str:
    """Fold a role title; no suffix removal — every token carries meaning."""
    return " ".join(_tokens(role))


def load_aliases(path: Path) -> dict[str, str]:
    """Map each normalized alias to its group's canonical (first) member."""
    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    mapping: dict[str, str] = {}
    for group in doc.get("groups") or []:
        members = [normalize_company(str(m)) for m in group if str(m).strip()]
        if not members:
            continue
        canonical = members[0]
        for member in members:
            mapping[member] = canonical
    return mapping


def canonical_company(name: str, aliases: dict[str, str]) -> str:
    """Normalize, then collapse onto the alias group's canonical name."""
    normalized = normalize_company(name)
    return aliases.get(normalized, normalized)
