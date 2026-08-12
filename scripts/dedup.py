#!/usr/bin/env python3
"""Compare a scan batch against recorded applications.

Exit codes: 0 = there is something to look at (new vacancies, backlog rows, or
both), 1 = nothing at all, 2 = usage/IO error.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml  # noqa: E402

from jobsearch.backlog import DEFAULT_STALE_DAYS, load_thresholds, rows  # noqa: E402
from jobsearch.dedup import DEFAULT_REAPPLY_DAYS, classify_all  # noqa: E402
from jobsearch.normalize import load_aliases  # noqa: E402
from jobsearch.store import load  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def _read_scan(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    doc = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    doc = doc or {}
    if not isinstance(doc, dict):
        raise ValueError(f"{path} must contain a mapping, found {type(doc).__name__}")
    vacancies = doc.get("vacancies")
    if vacancies is None:
        raise ValueError(f"{path} has no top-level 'vacancies' key")
    if not isinstance(vacancies, list):
        raise ValueError(f"{path} 'vacancies' must be a list, found {type(vacancies).__name__}")
    for i, item in enumerate(vacancies):
        if not isinstance(item, dict):
            raise ValueError(f"{path} 'vacancies[{i}]' must be a mapping, found {type(item).__name__}")
    return list(vacancies)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", type=Path)
    parser.add_argument("--backlog", action="store_true")
    parser.add_argument("--applications", type=Path, default=REPO / "data" / "applications.yaml")
    parser.add_argument("--aliases", type=Path, default=REPO / "data" / "aliases.yaml")
    parser.add_argument("--rules", type=Path, default=REPO / "rules" / "skip_rules.yaml")
    parser.add_argument("--today", default=date.today().isoformat())
    parser.add_argument("--reapply-days", type=int, default=DEFAULT_REAPPLY_DAYS)
    parser.add_argument("--stale-days", type=int, default=DEFAULT_STALE_DAYS)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    if args.scan and args.backlog:
        parser.error(
            "--scan and --backlog are separate views; run them one at a time. "
            "Combined, a row in both prints twice and --json carries no backlog."
        )
    if not args.scan and not args.backlog:
        parser.error("one of --scan or --backlog is required")
    if args.backlog and args.as_json:
        parser.error("--backlog has no JSON form; run it without --json")

    try:
        candidates = _read_scan(args.scan) if args.scan else []
        existing = load(args.applications)
        aliases = load_aliases(args.aliases)
        # Only the backlog view bands rows, so a scan-only run must not fail
        # on a rules file it never reads.
        green_min, yellow_min = (
            load_thresholds(args.rules) if args.backlog else (0, 0)
        )
        today = date.fromisoformat(args.today)
    except FileNotFoundError as exc:
        print(f"error: file not found: {exc.filename}", file=sys.stderr)
        return 2
    except (ValueError, yaml.YAMLError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        # Anything else reading the inputs is still an input problem. Without
        # this it escapes and CPython exits 1 -- and 1 is defined as "nothing
        # to look at", so a wrongly shaped file would report a clean scan.
        print(f"error: cannot read inputs: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    def _print_backlog() -> int:
        backlog = rows(existing, today, green_min, yellow_min, args.stale_days, aliases)
        for row in backlog:
            waiting = "unknown age" if row.days_waiting is None else f"{row.days_waiting} days"
            unseen = (
                "never re-seen"
                if row.days_since_seen is None
                else f"last seen {row.days_since_seen} days ago"
            )
            mark = " · STALE" if row.stale else ""
            print(f"[        BACKLOG] {row.app.company} — {row.app.role}")
            # A row captured before scoring has no score; printing Python's
            # None at a person is not a rating.
            score = "no score" if row.app.score is None else str(row.app.score)
            print(f"{'':>18}{row.band} · {score} · waiting {waiting} · {unseen}{mark}")
        print(f"\n{len(backlog)} in backlog")
        return len(backlog)

    if args.backlog and not args.scan:
        return 0 if _print_backlog() > 0 else 1

    verdicts = classify_all(candidates, existing, aliases, today, args.reapply_days)
    counts = {name: 0 for name in ("new", "duplicate", "recent_rejection", "in_backlog")}
    for verdict in verdicts:
        counts[verdict.outcome] += 1

    if args.as_json:
        print(
            json.dumps(
                {
                    "counts": counts,
                    "verdicts": [
                        {
                            "company": v.company,
                            "role": v.role,
                            "outcome": v.outcome,
                            "reason": v.reason,
                        }
                        for v in verdicts
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        label = {
            "new": "NEW",
            "duplicate": "DUPLICATE",
            "recent_rejection": "RECENT REJECTION",
            "in_backlog": "IN BACKLOG",
        }
        for verdict in verdicts:
            print(f"[{label[verdict.outcome]:>17}] {verdict.company} — {verdict.role}")
            if verdict.outcome != "new":
                print(f"{'':>20}{verdict.reason}")
        print(
            f"\n{counts['new']} new · {counts['in_backlog']} in backlog · "
            f"{counts['duplicate']} duplicate · "
            f"{counts['recent_rejection']} recent rejection"
        )

    return 0 if counts["new"] + counts["in_backlog"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
