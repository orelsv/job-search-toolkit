"""Data model for a single job application."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

STATUSES = frozenset(
    {"lead", "packaged", "applied", "rejected", "interview", "offer"}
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

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(
                f"unknown status {self.status!r}; expected one of {sorted(STATUSES)}"
            )
        if self.response not in RESPONSES:
            raise ValueError(
                f"unknown response {self.response!r}; expected one of {sorted(RESPONSES)}"
            )
