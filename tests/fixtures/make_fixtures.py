#!/usr/bin/env python3
"""Regenerate the PDF fixtures. Run once; the outputs are committed.

Usage:  uv run python tests/fixtures/make_fixtures.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from pypdf import PdfWriter

HERE = Path(__file__).resolve().parent
CHROME_DEFAULT = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def render_good_pdf() -> None:
    chrome = os.environ.get("CHROME_PATH", CHROME_DEFAULT)
    if not Path(chrome).exists():
        sys.exit(f"Chrome not found at {chrome}; set CHROME_PATH and retry")
    subprocess.run(
        [
            chrome,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={HERE / 'good.pdf'}",
            (HERE / "good.html").as_uri(),
        ],
        check=True,
        capture_output=True,
    )
    print(f"wrote {HERE / 'good.pdf'}")


def write_blank_pdf(path: Path, pages: int) -> None:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)  # A4 in points
    with path.open("wb") as handle:
        writer.write(handle)
    print(f"wrote {path} ({pages} page(s), no text layer)")


if __name__ == "__main__":
    render_good_pdf()
    write_blank_pdf(HERE / "notext.pdf", 1)
    write_blank_pdf(HERE / "twopage.pdf", 2)
