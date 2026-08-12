"""Data model for a single job application."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

STATUSES = frozenset(
    {"lead", "packaged", "applied", "rejected", "interview", "offer", "skipped"}
)
RESPONSES = frozenset({"pending", "yes", "no"})


@dataclass(frozen=True)
class Application:
    company: str
    role: str
    status: str
    date_applied: date | None = None
    location: str = ""
    language: str = ""
    job_link: str = ""
    channel: str = ""
    source: str = ""
    docs: list[str] = field(default_factory=list)
    response: str = "pending"
    notes: str = ""
    # Set only on lead rows. `date_seen` is the age of the user's inaction;
    # `date_last_seen` is evidence the posting is still being advertised.
    score: int | None = None
    date_seen: date | None = None
    date_last_seen: date | None = None

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(
                f"unknown status {self.status!r}; expected one of {sorted(STATUSES)}"
            )
        if self.response not in RESPONSES:
            raise ValueError(
                f"unknown response {self.response!r}; expected one of {sorted(RESPONSES)}"
            )
