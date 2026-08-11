# Lead Backlog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Capture every rated-but-unapplied vacancy as a `lead` row and surface it in the scan report with the age of the debt, so older high-rated finds stop losing to whatever arrived this morning.

**Architecture:** `lead` rows live in the existing `data/applications.yaml`. `jobsearch/dedup.py` gains a fourth outcome, `in_backlog`, so a stored lead is never mistaken for an application already sent. A new `jobsearch/backlog.py` selects, bands and orders those rows. `scripts/dedup.py` reports them and `scripts/record.py` writes them.

**Tech Stack:** Python ≥3.12, PyYAML, pytest, uv.

Design: `docs/superpowers/specs/2026-08-11-lead-backlog-design.md`

## Global Constraints

- Python floor `>=3.12` (`pyproject.toml:5`). Union syntax `int | None` is available; do not add `typing.Optional`.
- Run everything through `uv run` — never a bare `python`/`pytest`.
- All 91 existing tests must stay green after every task.
- Exit-code discipline: `2` means malformed input or a usage error and must never be reachable by an ordinary empty result. A broad `except` that lands on `1` is the defect class this repo has already been bitten by (`scripts/dedup.py:64-69`).
- Never store the 🟢/🟡 band. It is recomputed from `score` and the thresholds in `rules/skip_rules.yaml`.
- Wrong shape is an error, not a default (the precedent is `jobsearch/normalize.py:95-98`).
- Work on branch `feat/lead-backlog`. Never commit to `main`.

---

### Task 1: Model and store carry the three new fields

**Files:**
- Modify: `jobsearch/models.py:8-10` (statuses), `jobsearch/models.py:16-27` (fields)
- Modify: `jobsearch/store.py:12-25` (`_FIELDS`), `jobsearch/store.py:38-61` (`load`)
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `Application.score: int | None`, `Application.date_seen: date | None`, `Application.date_last_seen: date | None`, and the status string `"skipped"` in `jobsearch.models.STATUSES`. Every later task depends on these exact names.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_store.py`:

```python
def test_lead_fields_survive_a_save_load_round_trip(tmp_path):
    from datetime import date

    from jobsearch.models import Application
    from jobsearch.store import load, save

    path = tmp_path / "apps.yaml"
    save(
        path,
        [
            Application(
                company="Fresh AG",
                role="SOC Analyst",
                status="lead",
                score=82,
                date_seen=date(2026, 8, 2),
                date_last_seen=date(2026, 8, 11),
            )
        ],
    )
    back = load(path)[0]
    assert back.score == 82
    assert back.date_seen == date(2026, 8, 2)
    assert back.date_last_seen == date(2026, 8, 11)


def test_skipped_is_a_valid_status(tmp_path):
    from jobsearch.models import Application

    app = Application(company="Fresh AG", role="SOC Analyst", status="skipped")
    assert app.status == "skipped"


def test_score_written_as_a_string_is_read_as_an_int(tmp_path):
    from jobsearch.store import load

    path = tmp_path / "apps.yaml"
    path.write_text(
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        '    score: "82"\n',
        encoding="utf-8",
    )
    assert load(path)[0].score == 82
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_store.py -k "lead_fields or skipped_is or score_written" -v`
Expected: FAIL — `TypeError: Application.__init__() got an unexpected keyword argument 'score'` on the first two, `AttributeError` on the third.

- [ ] **Step 3: Add the fields and the status**

In `jobsearch/models.py`, replace the `STATUSES` frozenset:

```python
STATUSES = frozenset(
    {"lead", "packaged", "applied", "rejected", "interview", "offer", "skipped"}
)
```

and append three fields to `Application`, after `notes`:

```python
    notes: str = ""
    # Set only on lead rows. `date_seen` is the age of the user's inaction;
    # `date_last_seen` is evidence the posting is still being advertised.
    score: int | None = None
    date_seen: date | None = None
    date_last_seen: date | None = None
```

- [ ] **Step 4: Teach the store to read and write them**

In `jobsearch/store.py`, extend `_FIELDS`:

```python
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
```

Add a coercion helper beside `_coerce_date`:

```python
def _coerce_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    return int(value)
```

and three more arguments in `load`, after `notes=...`:

```python
                notes=str(row.get("notes", "")),
                score=_coerce_int(row.get("score")),
                date_seen=_coerce_date(row.get("date_seen")),
                date_last_seen=_coerce_date(row.get("date_last_seen")),
```

`save` needs no change: it walks `_FIELDS` and already converts any `date` with `isoformat()` (`store.py:69-73`).

- [ ] **Step 5: Run the whole suite**

Run: `uv run pytest -q`
Expected: PASS — 94 passed (91 existing + 3 new).

- [ ] **Step 6: Commit**

```bash
git add jobsearch/models.py jobsearch/store.py tests/test_store.py
git commit -m "feat: lead rows carry a score and two sighting dates"
```

---

### Task 2: `in_backlog`, and precedence that beats row order

**Files:**
- Modify: `jobsearch/dedup.py:11` (`OUTCOMES`), `jobsearch/dedup.py:43-83` (`classify`)
- Test: `tests/test_dedup.py`

**Interfaces:**
- Consumes: `Application.score`, `Application.date_seen` from Task 1.
- Produces: the outcome string `"in_backlog"` in `jobsearch.dedup.OUTCOMES`. Tasks 5 and 7 render it.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_dedup.py`:

```python
def _lead(company, role, score=None, seen=None, last_seen=None):
    return Application(
        company=company,
        role=role,
        status="lead",
        score=score,
        date_seen=seen,
        date_last_seen=last_seen,
    )


def test_a_stored_lead_is_in_backlog_not_duplicate():
    existing = [_lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2))]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "in_backlog"
    assert v.matched is existing[0]
    assert "2026-08-02" in v.reason


def test_skipped_reads_as_duplicate():
    existing = [_app("Fresh AG", "SOC Analyst", "skipped")]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_applied_beats_lead_when_the_lead_row_comes_first():
    existing = [
        _lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
        _app("Fresh AG", "SOC Analyst", "applied", date(2026, 8, 9)),
    ]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_applied_beats_lead_when_the_lead_row_comes_last():
    """The same fixture in the opposite order. Two orders, or the assertion
    proves nothing about precedence -- only about this arrangement."""
    existing = [
        _app("Fresh AG", "SOC Analyst", "applied", date(2026, 8, 9)),
        _lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
    ]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_a_lead_at_a_company_that_rejected_another_role_is_still_in_backlog():
    existing = [
        _app("Litware AG", "System Engineer Entra ID", "rejected", date(2026, 7, 1)),
        _lead("Litware AG", "SOC Analyst", score=71, seen=date(2026, 8, 2)),
    ]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "in_backlog"
```

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest tests/test_dedup.py -k "in_backlog or skipped_reads or beats_lead" -v`
Expected: FAIL — the first returns `duplicate` instead of `in_backlog`; `test_applied_beats_lead_when_the_lead_row_comes_first` returns `in_backlog` only after the next step exists, so at this point it passes for the wrong reason. That is expected and is exactly why the reversed-order twin is in the suite.

- [ ] **Step 3: Rewrite the match block in `classify`**

In `jobsearch/dedup.py`, extend the outcomes tuple:

```python
OUTCOMES = ("new", "duplicate", "recent_rejection", "in_backlog")
```

and replace the whole `for app in same_company:` loop that returns `duplicate` (`dedup.py:49-62`) with:

```python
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
```

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest -q`
Expected: PASS — 99 passed. If `test_candidates_within_the_same_batch_deduplicate_against_each_other` fails here, do **not** patch it: Task 3 is the fix, and seeing it fail first is the point.

- [ ] **Step 5: Commit**

```bash
git add jobsearch/dedup.py tests/test_dedup.py
git commit -m "feat: a stored lead reports as in_backlog, not as a duplicate"
```

---

### Task 3: In-batch duplicates stop borrowing the `lead` status

**Files:**
- Modify: `jobsearch/dedup.py:86-109` (`classify_all`)
- Test: `tests/test_dedup.py`

**Interfaces:**
- Consumes: `classify` from Task 2.
- Produces: `classify_all` with the same signature; the synthetic `Application(status="lead")` is gone.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_dedup.py`:

```python
def test_second_sighting_in_one_batch_is_a_duplicate_not_a_backlog_row():
    """Two channels, one scan, one vacancy. It has never been in the backlog,
    so it must not be reported as sitting in one."""
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Fresh GmbH", "role": "SOC Analyst"},
    ]
    verdicts = classify_all(candidates, [], ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["new", "duplicate"]
    assert "batch" in verdicts[1].reason


def test_a_backlogged_vacancy_arriving_twice_reports_backlog_then_batch():
    existing = [_lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2))]
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Fresh GmbH", "role": "SOC Analyst"},
    ]
    verdicts = classify_all(candidates, existing, ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["in_backlog", "duplicate"]
```

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest tests/test_dedup.py -k "one_batch or arriving_twice" -v`
Expected: FAIL — the second verdict reads `in_backlog`, because the synthetic row appended by `classify_all` carries `status="lead"`.

- [ ] **Step 3: Replace `classify_all`**

In `jobsearch/dedup.py`, replace the whole function body:

```python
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
```

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest -q`
Expected: PASS — 101 passed, including the pre-existing `test_candidates_within_the_same_batch_deduplicate_against_each_other`.

- [ ] **Step 5: Commit**

```bash
git add jobsearch/dedup.py tests/test_dedup.py
git commit -m "fix: batch duplicates no longer masquerade as backlog rows"
```

---

### Task 4: `jobsearch/backlog.py` — selection, banding, ordering, staleness

**Files:**
- Create: `jobsearch/backlog.py`
- Create: `tests/test_backlog.py`

**Interfaces:**
- Consumes: `Application` from Task 1.
- Produces, all imported by Task 5:
  - `DEFAULT_STALE_DAYS: int = 21`
  - `band(score: int | None, green_min: int, yellow_min: int) -> str` → `"green" | "yellow" | "below" | "unrated"`
  - `load_thresholds(path: Path) -> tuple[int, int]` → `(green_min, yellow_min)`
  - `BacklogRow` with attributes `app`, `days_waiting`, `days_since_seen`, `stale`, `band`
  - `rows(apps, today, green_min, yellow_min, stale_days=DEFAULT_STALE_DAYS) -> list[BacklogRow]`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_backlog.py`:

```python
from datetime import date

import pytest

from jobsearch.backlog import (
    DEFAULT_STALE_DAYS,
    band,
    load_thresholds,
    rows,
)
from jobsearch.models import Application

TODAY = date(2026, 8, 11)


def _lead(company, role, score=None, seen=None, last_seen=None):
    return Application(
        company=company,
        role=role,
        status="lead",
        score=score,
        date_seen=seen,
        date_last_seen=last_seen,
    )


def test_only_lead_rows_are_selected():
    apps = [
        _lead("Fresh AG", "SOC Analyst", score=80, seen=date(2026, 8, 1)),
        Application(company="Adatum", role="IT Sec", status="applied"),
        Application(company="Litware", role="SOC", status="skipped"),
    ]
    assert [r.app.company for r in rows(apps, TODAY, 70, 40)] == ["Fresh AG"]


def test_band_follows_the_thresholds_it_is_given():
    assert band(82, 70, 40) == "green"
    assert band(55, 70, 40) == "yellow"
    assert band(12, 70, 40) == "below"
    assert band(None, 70, 40) == "unrated"
    # The same score re-bands when the thresholds move; nothing is stored.
    assert band(82, 90, 40) == "yellow"


def test_highest_score_first_then_longest_waiting():
    apps = [
        _lead("Low", "R", score=50, seen=date(2026, 8, 10)),
        _lead("HighNew", "R", score=90, seen=date(2026, 8, 10)),
        _lead("HighOld", "R", score=90, seen=date(2026, 8, 1)),
    ]
    assert [r.app.company for r in rows(apps, TODAY, 70, 40)] == [
        "HighOld",
        "HighNew",
        "Low",
    ]


def test_days_waiting_counts_from_first_sighting():
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 8, 2), last_seen=date(2026, 8, 10))]
    assert rows(apps, TODAY, 70, 40)[0].days_waiting == 9


def test_staleness_counts_from_the_last_sighting_not_the_first():
    """An old debt against a posting advertised yesterday is not stale."""
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 6, 1), last_seen=date(2026, 8, 10))]
    row = rows(apps, TODAY, 70, 40)[0]
    assert row.days_waiting == 71
    assert row.days_since_seen == 1
    assert row.stale is False


def test_a_row_unseen_past_the_threshold_is_stale():
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 6, 1), last_seen=date(2026, 7, 1))]
    assert rows(apps, TODAY, 70, 40)[0].stale is True


def test_the_stale_boundary_is_exclusive():
    exactly = TODAY.toordinal() - DEFAULT_STALE_DAYS
    apps = [_lead("Fresh AG", "R", score=80, last_seen=date.fromordinal(exactly))]
    assert rows(apps, TODAY, 70, 40)[0].stale is False


def test_a_row_never_seen_again_falls_back_to_the_first_sighting():
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 6, 1), last_seen=None)]
    assert rows(apps, TODAY, 70, 40)[0].days_since_seen == 71


def test_a_row_with_no_dates_at_all_is_not_stale_and_does_not_crash():
    apps = [_lead("Fresh AG", "R", score=80)]
    row = rows(apps, TODAY, 70, 40)[0]
    assert row.days_waiting is None
    assert row.days_since_seen is None
    assert row.stale is False


def test_thresholds_are_read_from_the_rules_file(tmp_path):
    p = tmp_path / "skip_rules.yaml"
    p.write_text("rating:\n  green_min: 70\n  yellow_min: 40\n", encoding="utf-8")
    assert load_thresholds(p) == (70, 40)


def test_a_rules_file_without_thresholds_is_an_error_not_a_default(tmp_path):
    p = tmp_path / "skip_rules.yaml"
    p.write_text("rating:\n  hard_blocker_forces: red\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_thresholds(p)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest tests/test_backlog.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'jobsearch.backlog'`.

- [ ] **Step 3: Write the module**

Create `jobsearch/backlog.py`:

```python
"""Select, band and order the vacancies that were rated but never acted on."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from jobsearch.models import Application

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
    rating = doc.get("rating") or {}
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
) -> list[BacklogRow]:
    """Backlog rows, highest score first, longest-waiting first within a score."""
    out: list[BacklogRow] = []
    for app in apps:
        if app.status != "lead":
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
```

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest -q`
Expected: PASS — 112 passed.

- [ ] **Step 5: Commit**

```bash
git add jobsearch/backlog.py tests/test_backlog.py
git commit -m "feat: backlog selection, banding, ordering and staleness"
```

---

### Task 5: `scripts/dedup.py` reports the backlog, and the exit contract changes

**Files:**
- Modify: `scripts/dedup.py:1-5` (docstring), `scripts/dedup.py:43-106` (`main`)
- Test: `tests/test_dedup_cli.py`

**Interfaces:**
- Consumes: `in_backlog` from Task 2; `DEFAULT_STALE_DAYS`, `load_thresholds`, `rows` from Task 4.
- Produces: `--backlog`, `--rules`, `--stale-days` flags; JSON `counts` gains an `in_backlog` key.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_dedup_cli.py`:

```python
LEAD_APPS = (
    "applications:\n"
    "  - company: Fresh AG\n"
    "    role: SOC Analyst\n"
    "    status: lead\n"
    "    score: 82\n"
    "    date_seen: 2026-08-02\n"
    "    date_last_seen: 2026-08-10\n"
)
RULES = "rating:\n  green_min: 70\n  yellow_min: 40\n"


def test_a_backlog_row_is_reported_and_exits_zero(tmp_path: Path):
    """Backlog-only must not land on 1 = "nothing new": the skill stops there,
    and the backlog would be invisible again."""
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases),
         "--rules", str(rules), "--today", "2026-08-11", "--json"]
    )
    assert r.returncode == 0, r.stderr
    payload = json.loads(r.stdout)
    assert payload["counts"]["in_backlog"] == 1
    assert payload["counts"]["new"] == 0
    assert payload["verdicts"][0]["outcome"] == "in_backlog"


def test_only_duplicates_still_exit_one(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n  - company: Fresh AG\n    role: SOC Analyst\n    status: applied\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases),
         "--rules", str(rules), "--today", "2026-08-11"]
    )
    assert r.returncode == 1


def test_backlog_flag_lists_rows_without_a_scan(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    rules = _write(tmp_path / "rules.yaml", RULES)
    r = _run(["--backlog", "--applications", str(apps), "--rules", str(rules),
              "--today", "2026-08-11"])
    assert r.returncode == 0, r.stderr
    assert "Fresh AG" in r.stdout
    assert "green" in r.stdout
    assert "9 days" in r.stdout


def test_backlog_flag_on_an_empty_backlog_exits_one(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    r = _run(["--backlog", "--applications", str(apps), "--rules", str(rules),
              "--today", "2026-08-11"])
    assert r.returncode == 1


def test_neither_scan_nor_backlog_is_a_usage_error(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    r = _run(["--applications", str(apps)])
    assert r.returncode == 2
    assert "--scan" in r.stderr


def test_a_rules_file_without_thresholds_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    rules = _write(tmp_path / "rules.yaml", "rating:\n  hard_blocker_forces: red\n")
    r = _run(["--backlog", "--applications", str(apps), "--rules", str(rules),
              "--today", "2026-08-11"])
    assert r.returncode == 2
    assert "error:" in r.stderr
```

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest tests/test_dedup_cli.py -k "backlog or only_duplicates or neither_scan or rules_file_without" -v`
Expected: FAIL — `unrecognized arguments: --rules`, exit 2 from argparse.

- [ ] **Step 3: Rewrite the CLI**

Replace the module docstring of `scripts/dedup.py`:

```python
"""Compare a scan batch against recorded applications.

Exit codes: 0 = there is something to look at (new vacancies, backlog rows, or
both), 1 = nothing at all, 2 = usage/IO error.
"""
```

Extend the imports:

```python
from jobsearch.backlog import DEFAULT_STALE_DAYS, load_thresholds, rows  # noqa: E402
from jobsearch.dedup import DEFAULT_REAPPLY_DAYS, classify_all  # noqa: E402
```

Replace the argument block (`dedup.py:45-51`) with:

```python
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

    if not args.scan and not args.backlog:
        parser.error("one of --scan or --backlog is required")
```

Replace the input-reading `try` block so it loads the thresholds too, and skips the scan when only `--backlog` was asked for:

```python
    try:
        candidates = _read_scan(args.scan) if args.scan else []
        existing = load(args.applications)
        aliases = load_aliases(args.aliases)
        green_min, yellow_min = load_thresholds(args.rules)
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
```

Insert the `--backlog` branch immediately after that block, before the verdict logic:

```python
    def _print_backlog() -> int:
        backlog = rows(existing, today, green_min, yellow_min, args.stale_days)
        for row in backlog:
            waiting = "unknown age" if row.days_waiting is None else f"{row.days_waiting} days"
            unseen = (
                "never re-seen"
                if row.days_since_seen is None
                else f"last seen {row.days_since_seen} days ago"
            )
            mark = " · STALE" if row.stale else ""
            print(f"[        BACKLOG] {row.app.company} — {row.app.role}")
            print(f"{'':>18}{row.band} · {row.app.score} · waiting {waiting} · {unseen}{mark}")
        print(f"\n{len(backlog)} in backlog")
        return len(backlog)

    if args.backlog and not args.scan:
        return 0 if _print_backlog() > 0 else 1
```

Extend the counters and the exit (`dedup.py:71-106`):

```python
    verdicts = classify_all(candidates, existing, aliases, today, args.reapply_days)
    counts = {name: 0 for name in ("new", "duplicate", "recent_rejection", "in_backlog")}
    for verdict in verdicts:
        counts[verdict.outcome] += 1
```

In the human-readable branch, extend the label map and print the backlog first:

```python
        label = {
            "new": "NEW",
            "duplicate": "DUPLICATE",
            "recent_rejection": "RECENT REJECTION",
            "in_backlog": "IN BACKLOG",
        }
        if args.backlog:
            _print_backlog()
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
```

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest -q`
Expected: PASS — 118 passed. `test_scan_file_empty_vacancies_list_exits_one` and `test_exit_one_when_everything_is_a_duplicate` must still pass unchanged; if either now returns 0, the exit contract has been widened too far.

- [ ] **Step 5: Commit**

```bash
git add scripts/dedup.py tests/test_dedup_cli.py
git commit -m "feat: report the backlog and widen exit 0 to cover it"
```

---

### Task 6: `record.py` writes leads and updates a sighting

**Files:**
- Modify: `scripts/record.py:36-54` (arguments), `scripts/record.py:56-110` (entry build, match, write)
- Test: `tests/test_record.py`

**Interfaces:**
- Consumes: `Application.score`, `date_seen`, `date_last_seen`, status `skipped` from Task 1.
- Produces: `--score`, `--seen`, `--seen-again` flags on `scripts/record.py`. Task 7's skill calls them.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_record.py`:

```python
def test_recording_a_lead_stores_score_and_both_dates(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--score", "82", "--seen", "2026-08-02",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    row = doc["applications"][0]
    assert row["score"] == 82
    assert row["date_seen"] == "2026-08-02"
    assert row["date_last_seen"] == "2026-08-02"
    assert row["date_applied"] is None


def test_seen_again_updates_last_seen_and_score_only(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: 82\n"
        "    date_seen: 2026-08-02\n"
        "    date_last_seen: 2026-08-02\n"
        "    notes: keep me\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--seen-again", "--seen", "2026-08-11", "--score", "84",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1
    row = doc["applications"][0]
    assert row["date_last_seen"] == "2026-08-11"
    assert row["date_seen"] == "2026-08-02"
    assert row["score"] == 84
    assert row["notes"] == "keep me"


def test_seen_again_refuses_to_touch_an_applied_row(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: applied\n"
        "    date_applied: 2026-08-09\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--seen-again", "--seen", "2026-08-11",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2
    assert "lead" in r.stderr
    assert "2026-08-09" in apps.read_text(encoding="utf-8")


def test_seen_again_with_no_matching_row_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Nobody", "--role", "SOC Analyst", "--status", "lead",
              "--seen-again", "--applications", str(apps), "--aliases", str(aliases),
              "--no-commit"])
    assert r.returncode == 2


def test_seen_again_on_a_non_lead_status_is_a_usage_error(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "applied",
              "--seen-again", "--applications", str(apps), "--aliases", str(aliases),
              "--no-commit"])
    assert r.returncode == 2


def test_applying_to_a_backlogged_vacancy_keeps_both_rows(tmp_path: Path):
    """record.py appends. The lead row stays; dedup precedence is what makes
    the pair read correctly (see tests/test_dedup.py)."""
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: 82\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "applied",
              "--date", "2026-08-11", "--force",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert [row["status"] for row in doc["applications"]] == ["lead", "applied"]
```

If `tests/test_record.py` does not already import `yaml`, add `import yaml` at the top.

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest tests/test_record.py -k "lead_stores or seen_again or backlogged" -v`
Expected: FAIL — `unrecognized arguments: --score`, exit 2 from argparse.

- [ ] **Step 3: Add the arguments**

In `scripts/record.py`, after the `--notes` argument:

```python
    parser.add_argument("--score", type=int, default=None)
    parser.add_argument("--seen", default=None,
                        help="date of this sighting (default: today)")
    parser.add_argument("--seen-again", dest="seen_again", action="store_true",
                        help="update an existing lead's last-seen date and score")
```

- [ ] **Step 4: Add the update path and the lead dates**

In `scripts/record.py`, add the import:

```python
from dataclasses import replace  # noqa: E402
```

Immediately after `args = parser.parse_args(argv)`:

```python
    if args.seen_again and args.status != "lead":
        parser.error("--seen-again updates lead rows only")
```

Inside the existing `try` block, replace the `entry = Application(...)` construction with:

```python
        applied = date.fromisoformat(args.date_applied) if args.date_applied else None
        seen = date.fromisoformat(args.seen) if args.seen else date.today()
        entry = Application(
            company=args.company,
            role=args.role,
            status=args.status,
            date_applied=applied,
            location=args.location,
            language=args.language,
            job_link=args.job_link,
            channel=args.channel,
            source=args.source,
            docs=list(args.docs),
            response=args.response,
            notes=args.notes,
            score=args.score,
            # A lead is dated by when it was seen, not by an application that
            # has not happened. Both dates start equal; only the second moves.
            date_seen=seen if args.status == "lead" else None,
            date_last_seen=seen if args.status == "lead" else None,
        )
```

Then replace `record.py:86-87` — the two existing `company_key` / `role_key`
lines — with the block below. It re-states those two lines and adds the update
path above the duplicate-detection loop, which stays exactly as it is.

`seen` is already bound: it is assigned inside the `try` block in the previous
step, and a name assigned in a `try` survives it. Do **not** recompute it here —
a second `date.fromisoformat` outside the `try` would escape the handler that
turns a bad date into exit `2`, and land on exit `1`, which this CLI defines as
"already recorded".

```python
    company_key = canonical_company(entry.company, aliases)
    role_key = normalize_role(entry.role)

    if args.seen_again:
        for i, app in enumerate(existing):
            if (
                canonical_company(app.company, aliases) != company_key
                or normalize_role(app.role) != role_key
            ):
                continue
            if app.status != "lead":
                print(
                    f"error: '{app.company} — {app.role}' has status "
                    f"{app.status!r}; --seen-again updates lead rows only",
                    file=sys.stderr,
                )
                return 2
            # Deliberately narrow: only the two fields a re-sighting is
            # evidence about. This is not a general update mechanism.
            existing[i] = replace(
                app,
                date_last_seen=seen,
                score=args.score if args.score is not None else app.score,
            )
            try:
                save(args.applications, existing)
            except OSError as exc:
                print(f"error: cannot write {args.applications}: {exc}", file=sys.stderr)
                return 2
            print(f"seen again: {app.company} — {app.role} [{seen.isoformat()}]")
            return _commit(args, f"track: {app.company} — {app.role} [lead seen again]")
        print(
            f"error: no lead row for '{entry.company} — {entry.role}' to update",
            file=sys.stderr,
        )
        return 2
```

Finally, extract the commit tail (`record.py:111-147`) into a helper so both paths share it, keeping the load-bearing pathspec:

```python
def _commit(args, message: str) -> int:
    if args.no_commit:
        return 0
    applications_path = args.applications.resolve()
    repo_root = applications_path.parent
    try:
        add = _git(["add", str(applications_path)], repo_root)
    except FileNotFoundError:
        print(
            "error: entry was written to "
            f"{applications_path} but not committed: git is not installed",
            file=sys.stderr,
        )
        return 2
    if add.returncode != 0:
        print(
            "error: entry was written to "
            f"{applications_path} but not committed: git add failed: "
            f"{add.stderr.strip()}",
            file=sys.stderr,
        )
        return 2
    # The pathspec is load-bearing: without it `git commit` also commits
    # anything else already staged, so an entry could arrive carrying
    # unrelated work -- one entry per commit is the point of the audit trail.
    commit = _git(["commit", "-m", message, "--", str(applications_path)], repo_root)
    if commit.returncode != 0:
        print(
            "error: entry was written to "
            f"{applications_path} but not committed: git commit failed: "
            f"{commit.stderr.strip()}",
            file=sys.stderr,
        )
        return 2
    print(f"committed: {message}")
    return 0
```

and end `main` with:

```python
    print(f"recorded: {entry.company} — {entry.role} [{entry.status}]")
    return _commit(args, f"track: {entry.company} — {entry.role} [{entry.status}]")
```

- [ ] **Step 5: Run the whole suite**

Run: `uv run pytest -q`
Expected: PASS — 124 passed. The pre-existing commit tests in `tests/test_record.py` must still pass; they are what proves the extraction into `_commit` did not drop the pathspec.

- [ ] **Step 6: Commit**

```bash
git add scripts/record.py tests/test_record.py
git commit -m "feat: record leads and update a re-sighting narrowly"
```

---

### Task 7: The skill captures leads, and the docs tell the truth about exit codes

**Files:**
- Modify: `skills/job-scan-merge/SKILL.md:47-60` (dedup step), `:64-80` (rating step), `:81-100` (report)
- Modify: `docs/WORKFLOW.md:36-54` (dedup outcomes), `:56-69` (rate)
- Test: manual walkthrough, described below

**Interfaces:**
- Consumes: every flag and outcome from Tasks 2–6.
- Produces: no code.

- [ ] **Step 1: Update the dedup step in the skill**

In `skills/job-scan-merge/SKILL.md`, replace the "Drop everything that is not `new`" paragraph with:

```markdown
Keep `new` **and** `in_backlog`. Drop `duplicate` and `recent_rejection`, and
report those to the user in one line each — they are evidence the filter is
working, not noise.

An `in_backlog` vacancy is one you rated before and never applied to. It is not
a duplicate and must never be dropped: it is the whole reason this step exists.

Exit codes: `0` there is something to look at (new, backlog, or both) · `1`
nothing at all · `2` the scan file is broken. **A `2` is not an empty result.**
Say the input is malformed and stop; do not report "no new vacancies".
```

- [ ] **Step 2: Add lead capture to the rating step**

Append to Step 3 of the skill, after "Assign 🟢 / 🟡 / 🔴 from `rating`":

```markdown
5. **Capture every 🟢 and 🟡 as a lead, before showing the user anything.**
   A 🔴 is never captured: a hard blocker is a decision already made, not a debt.

```bash
uv run python scripts/record.py --company "<company>" --role "<role>" \
  --status lead --score <score> --job-link "<link>" --source <channel> --no-commit
```

   For a vacancy that came back as `in_backlog`, update the sighting instead:

```bash
uv run python scripts/record.py --company "<company>" --role "<role>" \
  --status lead --seen-again --score <score> --no-commit
```

   Use `--no-commit` on every call, then make **one** commit for the whole scan:

```bash
git commit -m "track: leads from the <date> scan" -- data/applications.yaml
```

   The pathspec is not optional. Without it the commit sweeps up whatever else
   is staged.
```

- [ ] **Step 3: Add the backlog section to the report format**

In the report template in the skill, insert **above** `## 🟢 Green (N)`:

```markdown
## 📌 In the backlog (N) — rated before, never applied to

| Role · Company | Band · score | Waiting | Posting |
|---|---|---|---|
| <role> · <company> | 🟢 82 | 9 days | last seen 1 day ago |

Sort highest score first. Mark a row `STALE` when the posting has not been seen
for 21 days — it may be closed; check before packaging.

This section comes first on purpose. New finds crowd out older, better-rated
ones, which is the failure this whole feature exists to prevent.
```

- [ ] **Step 4: Update `docs/WORKFLOW.md`**

In the "Dedup" section, replace the three-outcome list with four:

```markdown
- **NEW** — proceed.
- **IN BACKLOG** — you rated this before and did not apply. It carries the age
  of the debt and the score it got. Not a duplicate; not dropped.
- **DUPLICATE** — already recorded. Includes vacancies that arrived from two
  channels in the same batch, and companies matched through `data/aliases.yaml`.
- **RECENT REJECTION** — this employer rejected you within the re-apply window.
```

and add, after that list:

```markdown
Exit codes: `0` there is something to look at, `1` nothing at all, `2` the input
is malformed. `0` deliberately covers a backlog-only result: a scan that finds
nothing new but shows five debts is not an empty scan.

To see the backlog without running a scan:

```bash
uv run python scripts/dedup.py --backlog
```

A row leaves the backlog in exactly two ways: you apply to it (`record.py
--status applied`), or you say no (`record.py --status skipped`). Age alone
never removes a row — it only marks it `STALE`, because a debt you have been
avoiding for a month is the one most worth seeing.
```

- [ ] **Step 5: Walk the whole cycle by hand**

```bash
cd /tmp && rm -rf backlog-walk && mkdir backlog-walk && cd backlog-walk
printf 'applications: []\n' > apps.yaml
printf 'groups: []\n' > aliases.yaml
printf 'rating:\n  green_min: 70\n  yellow_min: 40\n' > rules.yaml
printf 'vacancies:\n  - company: Fresh AG\n    role: SOC Analyst (m/w/d)\n' > scan.yaml
cd ~/job_search

# 1. first scan: NEW, exit 0
uv run python scripts/dedup.py --scan /tmp/backlog-walk/scan.yaml \
  --applications /tmp/backlog-walk/apps.yaml --aliases /tmp/backlog-walk/aliases.yaml \
  --rules /tmp/backlog-walk/rules.yaml --today 2026-08-02; echo "exit=$?"

# 2. capture it as a lead
uv run python scripts/record.py --company "Fresh AG" --role "SOC Analyst" \
  --status lead --score 82 --seen 2026-08-02 \
  --applications /tmp/backlog-walk/apps.yaml --aliases /tmp/backlog-walk/aliases.yaml --no-commit

# 3. same scan nine days later: IN BACKLOG, exit 0 -- NOT duplicate, NOT exit 1
uv run python scripts/dedup.py --scan /tmp/backlog-walk/scan.yaml \
  --applications /tmp/backlog-walk/apps.yaml --aliases /tmp/backlog-walk/aliases.yaml \
  --rules /tmp/backlog-walk/rules.yaml --today 2026-08-11; echo "exit=$?"

# 4. the backlog on its own
uv run python scripts/dedup.py --backlog \
  --applications /tmp/backlog-walk/apps.yaml --rules /tmp/backlog-walk/rules.yaml \
  --today 2026-08-11; echo "exit=$?"

# 5. apply to it, then re-scan: DUPLICATE, exit 1
uv run python scripts/record.py --company "Fresh AG" --role "SOC Analyst" \
  --status applied --date 2026-08-11 --force \
  --applications /tmp/backlog-walk/apps.yaml --aliases /tmp/backlog-walk/aliases.yaml --no-commit
uv run python scripts/dedup.py --scan /tmp/backlog-walk/scan.yaml \
  --applications /tmp/backlog-walk/apps.yaml --aliases /tmp/backlog-walk/aliases.yaml \
  --rules /tmp/backlog-walk/rules.yaml --today 2026-08-11; echo "exit=$?"
```

Expected, in order: `exit=0` NEW · `exit=0` IN BACKLOG with "waiting 9 days" · `exit=0` one backlog row banded `green` · `exit=1` DUPLICATE.

Step 5 is the only check in this plan that exercises the gender marker
(`SOC Analyst (m/w/d)` in the scan against `SOC Analyst` in the record) together
with the new outcome. If it reports NEW instead of IN BACKLOG, normalization and
the new precedence disagree — stop and fix before committing.

- [ ] **Step 6: Run the whole suite and commit**

```bash
uv run pytest -q
git add skills/job-scan-merge/SKILL.md docs/WORKFLOW.md
git commit -m "docs: capture leads in the scan skill and document the exit contract"
```

Expected: 124 passed.

---

## After the plan

Two review passes before merge, each by a mind that did not write the code:
`reviewer` (logic), then `security-reviewer`. Both return SHIP or NO-SHIP.

Known gaps this plan does **not** close, carried forward deliberately:

- The 70/40 thresholds are still a proposal, and the arithmetic in the
  `rules/skip_rules.yaml` comment does not add up (65 against an actual 55).
- `DEFAULT_STALE_DAYS = 21` is a starting value, not a measurement.
- `data/applications.yaml` is tracked in git while the README tells the user to
  fork a public repository. A real backlog now accumulates in that file, which
  makes the exposure larger than it was, not smaller.
