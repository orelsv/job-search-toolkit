#!/usr/bin/env python3
"""Verify a rendered application package before it is sent.

Exit codes: 0 = every check passed, 1 = a check failed, 2 = usage/IO error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobsearch.checks import (  # noqa: E402
    CheckResult,
    check_no_placeholders,
    check_pages,
    check_text_extractable,
    check_word_ratio,
    extract_links,
    extract_pdf,
    html_to_text,
)


def _check_links(html: str, timeout: float) -> CheckResult:
    import httpx

    links = extract_links(html)
    if not links:
        return CheckResult("links", True, "no http(s) links in the document")
    broken: list[str] = []
    for url in dict.fromkeys(links):
        try:
            response = httpx.head(url, timeout=timeout, follow_redirects=True)
            if response.status_code >= 400:
                response = httpx.get(url, timeout=timeout, follow_redirects=True)
            if response.status_code >= 400:
                broken.append(f"{url} -> {response.status_code}")
        except Exception as exc:  # network failure is a failed check, not a crash
            broken.append(f"{url} -> {type(exc).__name__}")
    return CheckResult(
        name="links",
        passed=not broken,
        detail=(
            f"{len(set(links))} link(s), all reachable"
            if not broken
            else "unreachable: " + "; ".join(broken)
        ),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--html", required=True, type=Path)
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--check-links", action="store_true")
    parser.add_argument("--link-timeout", type=float, default=10.0)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    try:
        html_source = args.html.read_text(encoding="utf-8")
        pages, pdf_text = extract_pdf(args.pdf)
    except FileNotFoundError as exc:
        print(f"error: file not found: {exc.filename}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: cannot read package: {exc}", file=sys.stderr)
        return 2

    html_text = html_to_text(html_source)

    checks: list[CheckResult] = [
        check_pages(pages, args.pages),
        check_text_extractable(pdf_text),
        check_word_ratio(pdf_text, html_text),
        check_no_placeholders(html_source, "html"),
        check_no_placeholders(pdf_text, "pdf"),
    ]
    if args.check_links:
        checks.append(_check_links(html_source, args.link_timeout))

    passed = all(check.passed for check in checks)

    if args.as_json:
        print(
            json.dumps(
                {
                    "passed": passed,
                    "pdf": str(args.pdf),
                    "html": str(args.html),
                    "checks": [
                        {"name": c.name, "passed": c.passed, "detail": c.detail}
                        for c in checks
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for check in checks:
            mark = "PASS" if check.passed else "FAIL"
            print(f"[{mark}] {check.name}: {check.detail}")
        print("\nPACKAGE OK" if passed else "\nPACKAGE REJECTED — do not send")

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
