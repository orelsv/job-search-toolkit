"""Read and write data/applications.yaml."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import yaml

from jobsearch.models import Application

_FIELDS = (
    "company",
    "role",
    "status",
    "date_applied",
    "location",
    "language",
    "job_link",
    "channel",
    "source",
    "docs",
    "response",
    "notes",
    "score",
    "date_seen",
    "date_last_seen",
)


def _coerce_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _coerce_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    # A wrong shape is an error, not a silent coercion: `8.5` must not become
    # 8, and a list must fail as a ValueError like every other bad record,
    # because that is what load()'s docstring promises its callers.
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(
            f"score must be a whole number, got {type(value).__name__}: {value!r}"
        )
    return int(value)


def load(path: Path) -> list[Application]:
    """Parse applications.yaml. Raises ValueError on an invalid record."""
    text = path.read_text(encoding="utf-8")  # raises FileNotFoundError
    doc = yaml.safe_load(text) or {}
    rows = doc.get("applications") or []
    apps: list[Application] = []
    for row in rows:
        apps.append(
            Application(
                company=str(row.get("company", "")),
                role=str(row.get("role", "")),
                status=str(row.get("status", "lead")),
                date_applied=_coerce_date(row.get("date_applied")),
                location=str(row.get("location", "")),
                language=str(row.get("language", "")),
                job_link=str(row.get("job_link", "")),
                channel=str(row.get("channel", "")),
                source=str(row.get("source", "")),
                docs=list(row.get("docs") or []),
                response=str(row.get("response", "pending")),
                notes=str(row.get("notes", "")),
                score=_coerce_int(row.get("score")),
                date_seen=_coerce_date(row.get("date_seen")),
                date_last_seen=_coerce_date(row.get("date_last_seen")),
            )
        )
    return apps


def save(path: Path, apps: list[Application]) -> None:
    """Write applications.yaml, preserving insertion order."""
    rows = []
    for app in apps:
        row: dict[str, object] = {}
        for name in _FIELDS:
            value = getattr(app, name)
            if isinstance(value, date):
                value = value.isoformat()
            row[name] = value
        rows.append(row)
    # `write_text` truncates in place, keeping the inode. That is load-bearing:
    # `record.py` serialises concurrent runs with an flock on this path, and a
    # lock lives on the inode. Rewriting this as write-temp-then-os.replace --
    # the usual way to make a write atomic -- would leave one process holding
    # the old inode and another the new one, with no mutual exclusion left.
    # The price accepted for that: a crash mid-write leaves the file truncated.
    # It is recoverable from git history, which is why the trade is worth it.
    path.write_text(
        yaml.safe_dump(
            {"applications": rows},
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        ),
        encoding="utf-8",
    )
