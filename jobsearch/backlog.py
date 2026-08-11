"""Select, band and order the vacancies that were rated but never acted on."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from jobsearch.models import Application
from jobsearch.normalize import canonical_company, normalize_role

# A starting value, not a measurement: how long a posting may go unseen in the
# alerts before the row is worth re-checking. Correct it once real postings
# have been observed expiring.
DEFAULT_STALE_DAYS = 21


@dataclass(frozen=True)
class BacklogRow:
    app: Application
    days_waiting: int | None
    days_since_seen: int | None
    stale: bool
    band: str


def band(score: int | None, green_min: int, yellow_min: int) -> str:
    """Recompute the rating band. Never stored — thresholds move."""
    if score is None:
        return "unrated"
    if score >= green_min:
        return "green"
    if score >= yellow_min:
        return "yellow"
    return "below"


def load_thresholds(path: Path) -> tuple[int, int]:
    """Read green_min/yellow_min from rules/skip_rules.yaml."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    # Validate the shape before indexing it. A `rating:` written as a list
    # passes an `in` test -- a list DOES contain the string "green_min" -- and
    # then fails on indexing with a TypeError that names nothing useful.
    if not isinstance(doc, dict):
        raise ValueError(
            f"{path} must contain a mapping, found {type(doc).__name__}"
        )
    rating = doc.get("rating") or {}
    if not isinstance(rating, dict):
        raise ValueError(
            f"{path} 'rating' must be a mapping, found {type(rating).__name__}"
        )
    if "green_min" not in rating or "yellow_min" not in rating:
        raise ValueError(
            f"{path} has no rating.green_min / rating.yellow_min; "
            "a missing threshold is an error, not a default"
        )
    return int(rating["green_min"]), int(rating["yellow_min"])


def _age(start: date | None, today: date) -> int | None:
    return None if start is None else (today - start).days


def rows(
    apps: list[Application],
    today: date,
    green_min: int,
    yellow_min: int,
    stale_days: int = DEFAULT_STALE_DAYS,
    aliases: dict[str, str] | None = None,
) -> list[BacklogRow]:
    """Backlog rows, highest score first, longest-waiting first within a score."""
    aliases = aliases or {}
    # record.py appends and never rewrites, so applying to a backlogged
    # vacancy leaves its lead row sitting in the file. Without this, nothing
    # would ever leave the backlog view -- the one thing the design requires
    # an application or an explicit skip to do.
    decided = {
        (canonical_company(app.company, aliases), normalize_role(app.role))
        for app in apps
        if app.status != "lead"
    }
    out: list[BacklogRow] = []
    for app in apps:
        if app.status != "lead":
            continue
        if (canonical_company(app.company, aliases), normalize_role(app.role)) in decided:
            continue
        # Fall back to the first sighting: a row that was never seen again has
        # been unseen since the day it was captured.
        since_seen = _age(app.date_last_seen or app.date_seen, today)
        out.append(
            BacklogRow(
                app=app,
                days_waiting=_age(app.date_seen, today),
                days_since_seen=since_seen,
                stale=since_seen is not None and since_seen > stale_days,
                band=band(app.score, green_min, yellow_min),
            )
        )
    out.sort(key=lambda r: (-(r.app.score or 0), -(r.days_waiting or 0)))
    return out
