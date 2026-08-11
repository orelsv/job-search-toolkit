"""Decide whether a scanned vacancy is new, already seen, or recently rejected."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from jobsearch.models import Application
from jobsearch.normalize import canonical_company, normalize_role

OUTCOMES = ("new", "duplicate", "recent_rejection", "in_backlog")

DEFAULT_REAPPLY_DAYS = 180


@dataclass(frozen=True)
class Verdict:
    company: str
    role: str
    outcome: str
    reason: str
    matched: Application | None = None


def classify(
    candidate: dict,
    existing: list[Application],
    aliases: dict[str, str],
    today: date,
    reapply_days: int = DEFAULT_REAPPLY_DAYS,
) -> Verdict:
    """Classify one candidate against the existing application list.

    Precedence is deliberate: an exact company+role match is reported as a
    duplicate even when that application was a recent rejection, because
    "you already sent this" is the more actionable fact.
    """
    company_raw = str(candidate.get("company", "")).strip()
    role_raw = str(candidate.get("role", "")).strip()
    company_key = canonical_company(company_raw, aliases)
    role_key = normalize_role(role_raw)

    same_company = [
        app
        for app in existing
        if canonical_company(app.company, aliases) == company_key
    ]

    same_role = [
        app for app in same_company if normalize_role(app.role) == role_key
    ]
    # Applying to a backlogged vacancy appends an `applied` row and leaves the
    # older `lead` row in place, so the same company+role can match twice.
    # Precedence is fixed here rather than left to whichever row comes first.
    decided = [app for app in same_role if app.status != "lead"]
    if decided:
        app = decided[0]
        return Verdict(
            company=company_raw,
            role=role_raw,
            outcome="duplicate",
            reason=(
                f"already recorded as '{app.company} — {app.role}' "
                f"(status: {app.status}"
                + (f", {app.date_applied.isoformat()}" if app.date_applied else "")
                + ")"
            ),
            matched=app,
        )
    if same_role:
        app = same_role[0]
        since = f" since {app.date_seen.isoformat()}" if app.date_seen else ""
        score = "unrated" if app.score is None else f"score {app.score}"
        return Verdict(
            company=company_raw,
            role=role_raw,
            outcome="in_backlog",
            reason=f"already in the backlog{since} ({score}) — not applied to yet",
            matched=app,
        )

    for app in same_company:
        if app.status != "rejected" or app.date_applied is None:
            continue
        age = (today - app.date_applied).days
        if 0 <= age <= reapply_days:
            return Verdict(
                company=company_raw,
                role=role_raw,
                outcome="recent_rejection",
                reason=(
                    f"{app.company} rejected '{app.role}' {age} days ago "
                    f"({app.date_applied.isoformat()}); re-apply window is "
                    f"{reapply_days} days — prefer a recruiter DM"
                ),
                matched=app,
            )

    return Verdict(
        company=company_raw, role=role_raw, outcome="new", reason="not seen before"
    )


def classify_all(
    candidates: list[dict],
    existing: list[Application],
    aliases: dict[str, str],
    today: date,
    reapply_days: int = DEFAULT_REAPPLY_DAYS,
) -> list[Verdict]:
    """Classify a whole scan batch, including duplicates inside the batch.

    The batch is tracked as bare company+role keys rather than as synthetic
    `lead` rows: a vacancy seen twice in one scan has never been in the
    backlog, and must not borrow the status that says it has.
    """
    seen_in_batch: set[tuple[str, str]] = set()
    verdicts: list[Verdict] = []
    for candidate in candidates:
        company_raw = str(candidate.get("company", "")).strip()
        role_raw = str(candidate.get("role", "")).strip()
        key = (canonical_company(company_raw, aliases), normalize_role(role_raw))
        if key in seen_in_batch:
            verdicts.append(
                Verdict(
                    company=company_raw,
                    role=role_raw,
                    outcome="duplicate",
                    reason="second sighting of this vacancy in the same scan batch",
                )
            )
            continue
        seen_in_batch.add(key)
        verdicts.append(classify(candidate, existing, aliases, today, reapply_days))
    return verdicts
