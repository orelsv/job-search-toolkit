"""Pure checks over a rendered application package.

Every function here answers one narrow question and says so in `detail`.
None of them ask a language model whether the output "looks right".
"""

from __future__ import annotations

import html as html_module
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

_SCRIPT_STYLE = re.compile(
    r"<(script|style)\b.*?</\1>", re.IGNORECASE | re.DOTALL
)
_TAG = re.compile(r"<[^>]+>")
_PLACEHOLDER = re.compile(r"\{\{[^}]*\}\}")
_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str


def html_to_text(html: str) -> str:
    """Strip scripts, styles and tags; unescape entities; collapse whitespace."""
    without_blocks = _SCRIPT_STYLE.sub(" ", html)
    without_tags = _TAG.sub(" ", without_blocks)
    unescaped = html_module.unescape(without_tags)
    return " ".join(unescaped.replace("\xa0", " ").split())


def word_count(text: str) -> int:
    return len(text.split())


def check_pages(actual: int, expected: int) -> CheckResult:
    passed = actual == expected
    return CheckResult(
        name="page_count",
        passed=passed,
        detail=f"{actual} page(s); expected {expected}",
    )


def check_text_extractable(pdf_text: str, min_chars: int = 200) -> CheckResult:
    length = len(pdf_text.strip())
    passed = length >= min_chars
    return CheckResult(
        name="text_extractable",
        passed=passed,
        detail=(
            f"{length} characters extracted (minimum {min_chars}). "
            "An ATS reads this text — if it is empty the PDF is an image."
        ),
    )


def check_word_ratio(
    pdf_text: str, html_text: str, low: float = 0.8, high: float = 1.2
) -> CheckResult:
    html_words = word_count(html_text)
    pdf_words = word_count(pdf_text)
    if html_words == 0:
        return CheckResult(
            name="word_ratio",
            passed=False,
            detail="source HTML contains no words — nothing to compare against",
        )
    ratio = pdf_words / html_words
    passed = low <= ratio <= high
    return CheckResult(
        name="word_ratio",
        passed=passed,
        detail=(
            f"PDF {pdf_words} words vs HTML {html_words} words, "
            f"ratio {ratio:.1f} (accepted {low}–{high})"
        ),
    )


def check_no_placeholders(text: str, label: str) -> CheckResult:
    found = sorted(set(_PLACEHOLDER.findall(text)))
    return CheckResult(
        name=f"no_placeholders_{label}",
        passed=not found,
        detail=("none left" if not found else f"unfilled: {', '.join(found)}"),
    )


def extract_links(html: str) -> list[str]:
    """Return http(s) hrefs in document order, duplicates preserved."""
    return [
        href
        for href in _HREF.findall(html)
        if href.lower().startswith(("http://", "https://"))
    ]


def extract_pdf(path: Path) -> tuple[int, str]:
    """Return (page count, concatenated text) for a PDF."""
    reader = PdfReader(str(path))
    pages = len(reader.pages)
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    return pages, text
