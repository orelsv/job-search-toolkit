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


# This is the one check that performs network IO, so it stays here rather than
# in jobsearch/checks.py: that module is deterministic and network-free, and it
# is exercised many times per test run — an HTTP client inside it would destroy
# the property that makes it trustworthy. scripts/verify.py is already the IO
# boundary (file reads, argument parsing, output), so the link check belongs
# next to the rest of the IO rather than inside the pure-check module.

# Only these two mean the target is gone. Every other 4xx/5xx is the server
# declining to answer *us*, which says nothing about whether the link works for
# a human with a browser.
_DEAD_STATUSES = frozenset({404, 410})


def _check_links(html: str, timeout: float) -> CheckResult:
    import httpx

    links = extract_links(html)
    if not links:
        return CheckResult("links", True, "no http(s) links in the document")

    attempted_urls = list(dict.fromkeys(links))
    unreachable: list[str] = []
    bad_status: list[str] = []
    blocked: list[str] = []
    for url in attempted_urls:
        try:
            response = httpx.head(url, timeout=timeout, follow_redirects=True)
            if response.status_code >= 400:
                response = httpx.get(url, timeout=timeout, follow_redirects=True)
            code = response.status_code
            if code in _DEAD_STATUSES:
                bad_status.append(f"{url} -> {code}")
            elif code >= 400:
                # The host resolved and answered -- it just refused to answer a
                # non-browser client. LinkedIn returns 999 to any automated
                # request, and a LinkedIn URL is on nearly every technical CV.
                # That is not evidence the link is dead, so it does not fail
                # the package; it is reported as unverified.
                blocked.append(f"{url} -> {code}")
        except Exception as exc:  # connection-level failure, not a bad response
            unreachable.append(f"{url} -> {type(exc).__name__}")

    attempted = len(attempted_urls)

    if not unreachable and not bad_status:
        if blocked:
            return CheckResult(
                "links",
                True,
                f"{attempted} link(s), none dead; "
                + "not verifiable, the site refuses automated requests: "
                + "; ".join(blocked),
            )
        return CheckResult("links", True, f"{attempted} link(s), all reachable")

    # A dead network and dead links look identical per-URL (both raise or both
    # fail), but they are not the same finding. If every attempted URL merely
    # failed to connect and none of them came back with a real bad status, this
    # is a check that could not run, not evidence the links are broken.
    if not bad_status and len(unreachable) == attempted:
        return CheckResult(
            name="links",
            passed=False,
            detail=(
                f"could not complete the check: all {attempted} URL(s) were "
                "unreachable — this usually means no network connectivity, "
                "not that the links are broken"
            ),
        )

    parts: list[str] = []
    if bad_status:
        parts.append("dead: " + "; ".join(bad_status))
    if unreachable:
        parts.append("unreachable: " + "; ".join(unreachable))
    if blocked:
        parts.append("not verifiable (automated requests refused): " + "; ".join(blocked))
    return CheckResult(name="links", passed=False, detail="; ".join(parts))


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
