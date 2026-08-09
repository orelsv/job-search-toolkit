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
        "gruppe",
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
    kept = []
    for i, t in enumerate(tokens):
        if t in _LEGAL_SUFFIXES:
            continue
        # "and" is only noise inside the "GmbH & Co. KG" idiom, where it sits
        # between two legal-suffix tokens (e.g. "gmbh and co"). Judged against
        # ordinary names like "Marks & Spencer" it is real content, so only
        # drop it when BOTH original neighbours are themselves suffix tokens
        # — checked against the untouched `tokens` list, not `kept`, so an
        # already-dropped neighbour can't make a second "and" look eligible.
        if (
            t == "and"
            and 0 < i < len(tokens) - 1
            and tokens[i - 1] in _LEGAL_SUFFIXES
            and tokens[i + 1] in _LEGAL_SUFFIXES
        ):
            continue
        kept.append(t)
    # A name made entirely of suffix words (e.g. "AG") keeps its tokens,
    # otherwise it would normalize to the empty string and match everything.
    return " ".join(kept or tokens)


# German listings carry a gender marker in the title -- "(m/w/d)", "(w/m/d)",
# "(m/f/d)", sometimes without the brackets, sometimes "(all genders)". It is
# not part of the job. Left in, the same role reads as two different roles
# depending on which channel it arrived through, and the dedup silently misses
# it. Each alternative needs at least one slash-separated pair of single-letter
# gender codes, so "IT/OT" and "Level 2/3" are untouched.
_GENDER_MARKER = re.compile(
    r"\(?\s*(?:[mwfdxg]\s*/\s*){1,3}[mwfdxgn]\s*\)?|\(\s*all\s+genders?\s*\)",
    re.IGNORECASE,
)


def normalize_role(role: str) -> str:
    """Fold a role title, dropping only the gender marker; every other token
    carries meaning."""
    return " ".join(_tokens(_GENDER_MARKER.sub(" ", role)))


def load_aliases(path: Path) -> dict[str, str]:
    """Map each normalized alias to its group's canonical (first) member."""
    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    mapping: dict[str, str] = {}
    for group in doc.get("groups") or []:
        # A bare string is iterable, so `- Fabrikam` instead of `- [Fabrikam,
        # Northwind]` used to be read one character at a time and build a
        # silent per-letter alias map. Wrong shape is an error, not a default.
        if not isinstance(group, (list, tuple)):
            raise ValueError(
                f"alias group must be a list of names, got {type(group).__name__}: {group!r}"
            )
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
