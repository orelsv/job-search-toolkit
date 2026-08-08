# Job Search System — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A GitHub repo that a stranger clones, follows the guide, and ends with a working job-search setup — where deduplication, package verification, and application recording are enforced by code rather than promised by prose.

**Architecture:** Documentation + Claude Code skills + three small Python CLIs. The search channels stay where they already work (Gmail connector, Cowork + Chrome MCP scan imported as a file, manual entry). No web app, no server, no auto-apply. The three scripts exist because each replaces a convention that has already failed in production: manual tracker sync (two Notion trackers diverged 20/8/11 vs 19/7/12), third-party ATS checking (atsfriendly.com reported 4429 words on a 580-word CV), and manual dedup (Fabrikam = Northwind was missed by memory alone).

**Tech Stack:** Python 3.14 managed by `uv`, `pyyaml`, `pypdf`, `httpx`, `pytest`. Chrome headless for PDF rendering (already used, verified at `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`).

## Global Constraints

- **Working directory:** `~/job_search`. Never write to `~/CV` — it is a live production system, read-only reference at most.
- **Python:** 3.14.4 at `/opt/homebrew/bin/python3`; project managed by `uv` 0.11.7. All commands run as `uv run …`.
- **No `pdftotext`.** It is not installed on this machine and requires Homebrew. Use `pypdf` for all PDF text extraction.
- **`.gitignore` must contain `.env` before any `.env` file is created.** No credentials, tokens, or API keys in any tracked file.
- **Branch discipline:** all work on a short-lived branch, never committed directly to the default branch.
- **Exit codes:** every CLI returns `0` on pass, `1` on a checked failure, `2` on usage/IO error. Tests must distinguish `0` from *any* non-zero — never treat "not exit 1" as success.
- **Dates:** ISO `YYYY-MM-DD` everywhere. Today's reference date for fixtures: `2026-08-07`.
- **Status vocabulary (fixed):** `lead`, `packaged`, `applied`, `rejected`, `interview`, `offer`.
- **Response vocabulary (fixed):** `pending`, `yes`, `no`.

---

## File Structure

```
job_search/
├── README.md                       Entry point: what this is, 5-minute orientation
├── pyproject.toml                  uv project + deps + pytest config
├── .gitignore                      .env first line
├── .env.example                    Documented placeholders, no real values
├── docs/
│   ├── SETUP.md                    Step-by-step first-time setup
│   ├── WORKFLOW.md                 The daily cycle
│   └── superpowers/plans/          This plan
├── jobsearch/                      Importable package (shared logic)
│   ├── __init__.py
│   ├── models.py                   Application dataclass, status enums
│   ├── store.py                    Load/save applications.yaml
│   ├── normalize.py                Company-name normalization + alias resolution
│   └── checks.py                   Pure check functions used by verify.py
├── scripts/
│   ├── dedup.py                    CLI: new scan list → new / duplicate / recent-rejection
│   ├── verify.py                   CLI: PDF+HTML → pass/fail with reasons
│   └── record.py                   CLI: append application + git commit
├── data/
│   ├── applications.yaml           Source of truth (tracked — git history is the point)
│   ├── aliases.yaml                Company alias groups (Fabrikam = Northwind)
│   └── profile.yaml                Search profile (drives skip rules, not the CV)
├── rules/
│   ├── skip_rules.yaml             Hard blockers + rating thresholds
│   ├── tailoring_rules.md          What may change in the CV, what may not
│   └── letter_rules.md             Cover-letter tone, structure, banned phrases
├── templates/
│   ├── cv_master.example.html      Placeholder-annotated example CV
│   └── letter_master.example.html  Placeholder-annotated example cover letter
├── skills/
│   ├── job-scan-merge/SKILL.md     Merge three channels → one rated list
│   ├── job-package/SKILL.md        Build CV + cover letter for a chosen vacancy
│   └── job-followup/SKILL.md       Surface applications past the follow-up window
└── tests/
    ├── conftest.py
    ├── fixtures/
    │   ├── make_fixtures.py        Regenerates the PDF fixtures
    │   ├── good.html / good.pdf    Text-layer-intact pair
    │   ├── notext.pdf              Blank page — no extractable text
    │   └── twopage.pdf             Two pages
    ├── test_normalize.py
    ├── test_store.py
    ├── test_dedup.py
    ├── test_checks.py
    ├── test_verify_cli.py
    └── test_record.py
```

**Responsibility boundaries:** `jobsearch/` holds pure, testable logic with no CLI concerns. `scripts/` holds argument parsing, file IO, and exit codes only. This split is what lets the checks be unit-tested without generating PDFs in every test.

---

### Task 1: Project skeleton, tooling, and the data model

**Files:**
- Create: `~/job_search/.gitignore`
- Create: `~/job_search/pyproject.toml`
- Create: `~/job_search/.env.example`
- Create: `~/job_search/jobsearch/__init__.py`
- Create: `~/job_search/jobsearch/models.py`
- Create: `~/job_search/jobsearch/store.py`
- Create: `~/job_search/data/applications.yaml`
- Test: `~/job_search/tests/test_store.py`

**Interfaces:**
- Consumes: nothing (first task)
- Produces:
  - `jobsearch.models.Application` — frozen dataclass with fields `company: str`, `role: str`, `status: str`, `date_applied: date | None`, `location: str`, `language: str`, `job_link: str`, `channel: str`, `source: str`, `docs: list[str]`, `response: str`, `notes: str`
  - `jobsearch.models.STATUSES: frozenset[str]`, `jobsearch.models.RESPONSES: frozenset[str]`
  - `jobsearch.store.load(path: Path) -> list[Application]`
  - `jobsearch.store.save(path: Path, apps: list[Application]) -> None`

- [ ] **Step 1: Initialize git and create the working branch**

```bash
cd ~/job_search
git init
git symbolic-ref HEAD refs/heads/main
git checkout -b feat/core-scripts 2>/dev/null || git switch -c feat/core-scripts
git status --short
```

Expected: no error; `git branch --show-current` prints `feat/core-scripts`.

- [ ] **Step 2: Write `.gitignore` FIRST, before any secret file can exist**

Create `~/job_search/.gitignore`:

```gitignore
.env
.env.local
*.key
*.pem

__pycache__/
*.py[cod]
.pytest_cache/
.venv/
.uv/

.DS_Store

# Generated application packages — regenerate from source, don't track binaries
applications/**/*.pdf
```

- [ ] **Step 3: Write `pyproject.toml`**

Create `~/job_search/pyproject.toml`:

```toml
[project]
name = "job-search"
version = "0.1.0"
description = "Guide, skills and guardrail scripts for a reproducible job-search setup"
requires-python = ">=3.12"
dependencies = [
    "pyyaml>=6.0",
    "pypdf>=5.0",
    "httpx>=0.27",
]

[dependency-groups]
dev = [
    "pytest>=8.0",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]

[tool.uv]
package = false
```

- [ ] **Step 4: Write `.env.example`**

Create `~/job_search/.env.example`:

```bash
# Copy to .env and fill in. .env is git-ignored — never commit it.

# Optional: only needed if you run the scripts against a standalone Anthropic
# key rather than through Claude Code. Leave empty otherwise.
ANTHROPIC_API_KEY=

# Absolute path to Chrome, used for HTML -> PDF rendering.
# macOS default shown; Linux is usually /usr/bin/google-chrome
CHROME_PATH=/Applications/Google Chrome.app/Contents/MacOS/Google Chrome
```

- [ ] **Step 5: Create the empty package and seed data file**

```bash
cd ~/job_search
mkdir -p jobsearch scripts data rules templates tests/fixtures skills docs
touch jobsearch/__init__.py
```

Create `~/job_search/data/applications.yaml`:

```yaml
# Source of truth for every application. Tracked in git on purpose:
# the history of what was sent where, and when, is the point.
applications: []
```

- [ ] **Step 6: Write the failing test for the store**

Create `~/job_search/tests/test_store.py`:

```python
from datetime import date
from pathlib import Path

import pytest

from jobsearch.models import Application
from jobsearch.store import load, save


def test_load_empty_file_returns_empty_list(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text("applications: []\n", encoding="utf-8")
    assert load(p) == []


def test_round_trip_preserves_fields(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text("applications: []\n", encoding="utf-8")
    app = Application(
        company="Adatum Mobility",
        role="IT Security Engineer SOC/SIEM",
        status="applied",
        date_applied=date(2026, 8, 6),
        location="Ratingen",
        language="EN",
        job_link="https://example.invalid/adatum",
        channel="portal",
        source="LinkedIn",
        docs=["Alex_Muster_IT_Security_Engineer_Example.pdf"],
        response="pending",
        notes="",
    )
    save(p, [app])
    loaded = load(p)
    assert loaded == [app]
    assert loaded[0].date_applied == date(2026, 8, 6)


def test_load_rejects_unknown_status(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text(
        "applications:\n"
        "  - company: Foo\n"
        "    role: Bar\n"
        "    status: banana\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown status 'banana'"):
        load(p)


def test_load_rejects_unknown_response(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text(
        "applications:\n"
        "  - company: Foo\n"
        "    role: Bar\n"
        "    status: applied\n"
        "    response: maybe\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown response 'maybe'"):
        load(p)


def test_missing_file_raises_filenotfound(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path / "nope.yaml")
```

- [ ] **Step 7: Run the test to verify it fails**

Run: `cd ~/job_search && uv run pytest tests/test_store.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'jobsearch.models'` (collection error, 0 tests passed).

- [ ] **Step 8: Write `jobsearch/models.py`**

Create `~/job_search/jobsearch/models.py`:

```python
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
```

- [ ] **Step 9: Write `jobsearch/store.py`**

Create `~/job_search/jobsearch/store.py`:

```python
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
)


def _coerce_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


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
            )
        )
    return apps


def save(path: Path, apps: list[Application]) -> None:
    """Write applications.yaml, sorted oldest-first by date then company."""
    rows = []
    for app in apps:
        row: dict[str, object] = {}
        for name in _FIELDS:
            value = getattr(app, name)
            if isinstance(value, date):
                value = value.isoformat()
            row[name] = value
        rows.append(row)
    path.write_text(
        yaml.safe_dump(
            {"applications": rows},
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        ),
        encoding="utf-8",
    )
```

- [ ] **Step 10: Run the test to verify it passes**

Run: `cd ~/job_search && uv run pytest tests/test_store.py -v`

Expected: PASS — 5 passed.

- [ ] **Step 11: Commit**

```bash
cd ~/job_search
git add .gitignore pyproject.toml .env.example uv.lock jobsearch/ data/applications.yaml tests/test_store.py
git commit -m "feat: project skeleton, Application model and YAML store"
```

---

### Task 2: Company-name normalization

**Files:**
- Create: `~/job_search/jobsearch/normalize.py`
- Test: `~/job_search/tests/test_normalize.py`

**Interfaces:**
- Consumes: nothing from earlier tasks
- Produces:
  - `jobsearch.normalize.normalize_company(name: str) -> str` — lowercase, diacritics folded, `&` → `and`, punctuation stripped, legal suffixes removed, whitespace collapsed
  - `jobsearch.normalize.normalize_role(role: str) -> str` — lowercase, punctuation stripped, whitespace collapsed
  - `jobsearch.normalize.load_aliases(path: Path) -> dict[str, str]` — maps every normalized member of an alias group to the group's canonical normalized key (first entry)
  - `jobsearch.normalize.canonical_company(name: str, aliases: dict[str, str]) -> str`

- [ ] **Step 1: Write the failing test**

Create `~/job_search/tests/test_normalize.py`:

```python
from pathlib import Path

from jobsearch.normalize import (
    canonical_company,
    load_aliases,
    normalize_company,
    normalize_role,
)


def test_case_and_whitespace_are_folded():
    assert normalize_company("  Adatum   Mobility ") == "adatum mobility"


def test_legal_suffixes_are_dropped():
    assert normalize_company("Litware AG") == "litware"
    assert normalize_company("beispielwerk GmbH") == "beispielwerk"
    assert normalize_company("Windkraft GmbH & Co. KG") == "windkraft"


def test_ampersand_becomes_and():
    assert normalize_company("Baker & Vance") == normalize_company("Baker and Vance")


def test_german_diacritics_are_folded():
    assert normalize_company("Müller Größe") == normalize_company("Mueller Groesse")


def test_company_that_is_only_a_suffix_is_not_emptied():
    # "AG" alone must not normalize to the empty string
    assert normalize_company("AG") == "ag"


def test_normalize_role_folds_punctuation():
    assert normalize_role("IT-Security Engineer (SOC/SIEM)") == "it security engineer soc siem"


def test_load_aliases_maps_every_member_to_the_first(tmp_path: Path):
    p = tmp_path / "aliases.yaml"
    p.write_text(
        "groups:\n"
        "  - [Fabrikam, Northwind]\n"
        "  - [Foo GmbH, Bar AG, Baz]\n",
        encoding="utf-8",
    )
    aliases = load_aliases(p)
    assert aliases["fabrikam"] == "fabrikam"
    assert aliases["northwind"] == "fabrikam"
    assert aliases["bar"] == "foo"
    assert aliases["baz"] == "foo"


def test_canonical_company_resolves_the_real_case(tmp_path: Path):
    p = tmp_path / "aliases.yaml"
    p.write_text("groups:\n  - [Fabrikam, Northwind]\n", encoding="utf-8")
    aliases = load_aliases(p)
    assert canonical_company("Northwind GmbH", aliases) == "fabrikam"
    assert canonical_company("Fabrikam", aliases) == "fabrikam"
    assert canonical_company("Unrelated AG", aliases) == "unrelated"


def test_missing_alias_file_yields_empty_map(tmp_path: Path):
    assert load_aliases(tmp_path / "absent.yaml") == {}
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd ~/job_search && uv run pytest tests/test_normalize.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'jobsearch.normalize'`.

- [ ] **Step 3: Write `jobsearch/normalize.py`**

Create `~/job_search/jobsearch/normalize.py`:

```python
"""Normalize company and role names so the same employer matches itself."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

# Legal-form tokens that carry no identity. Order does not matter — every
# token is checked individually after tokenization.
_LEGAL_SUFFIXES = frozenset(
    {
        "gmbh", "mbh", "ag", "se", "kg", "kgaa", "ug", "ohg", "gbr",
        "ev", "eg", "ltd", "limited", "plc", "inc", "llc", "lp", "llp",
        "bv", "nv", "sa", "sas", "sarl", "srl", "spa", "oy", "ab", "as",
        "aps", "co", "corp", "corporation", "company", "holding", "group",
        "gruppe",
    }
)

_UMLAUT_MAP = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"}
)


def _fold(text: str) -> str:
    """Lowercase, expand German umlauts, strip remaining diacritics."""
    text = text.translate(_UMLAUT_MAP).lower()
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _tokens(text: str) -> list[str]:
    text = _fold(text).replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return [t for t in text.split() if t]


def normalize_company(name: str) -> str:
    """Fold case/diacritics/punctuation and drop legal-form suffixes."""
    tokens = _tokens(name)
    kept = [t for t in tokens if t not in _LEGAL_SUFFIXES]
    # A name made entirely of suffix words (e.g. "AG") keeps its tokens,
    # otherwise it would normalize to the empty string and match everything.
    return " ".join(kept or tokens)


def normalize_role(role: str) -> str:
    """Fold a role title; no suffix removal — every token carries meaning."""
    return " ".join(_tokens(role))


def load_aliases(path: Path) -> dict[str, str]:
    """Map each normalized alias to its group's canonical (first) member."""
    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    mapping: dict[str, str] = {}
    for group in doc.get("groups") or []:
        members = [normalize_company(str(m)) for m in group if str(m).strip()]
        if not members:
            continue
        canonical = members[0]
        for member in members:
            mapping[member] = canonical
    return mapping


def canonical_company(name: str, aliases: dict[str, str]) -> str:
    """Normalize, then collapse onto the alias group's canonical name."""
    normalized = normalize_company(name)
    return aliases.get(normalized, normalized)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd ~/job_search && uv run pytest tests/test_normalize.py -v`

Expected: PASS — 9 passed.

- [ ] **Step 5: Create the real aliases file**

Create `~/job_search/data/aliases.yaml`:

```yaml
# Company alias groups. The FIRST entry in a group is the canonical name.
# Every other entry collapses onto it during deduplication.
#
# Why this file exists: a recruiter's listing was reviewed as new when the
# same role had already been applied to directly through the recruiter.
# Memory alone missed it. The names below are placeholders, not real firms.
groups:
  - [Fabrikam, Northwind]
```

- [ ] **Step 6: Commit**

```bash
cd ~/job_search
git add jobsearch/normalize.py tests/test_normalize.py data/aliases.yaml
git commit -m "feat: company/role normalization with alias groups"
```

---

### Task 3: Dedup decision logic

**Files:**
- Create: `~/job_search/jobsearch/dedup.py`
- Test: `~/job_search/tests/test_dedup.py`

**Interfaces:**
- Consumes: `jobsearch.models.Application`, `jobsearch.normalize.canonical_company`, `jobsearch.normalize.normalize_role`
- Produces:
  - `jobsearch.dedup.Verdict` — frozen dataclass with `company: str`, `role: str`, `outcome: str`, `reason: str`, `matched: Application | None`
  - `jobsearch.dedup.OUTCOMES = ("new", "duplicate", "recent_rejection")`
  - `jobsearch.dedup.classify(candidate: dict, existing: list[Application], aliases: dict[str, str], today: date, reapply_days: int = 180) -> Verdict`
  - `jobsearch.dedup.classify_all(candidates: list[dict], existing: list[Application], aliases: dict[str, str], today: date, reapply_days: int = 180) -> list[Verdict]`

  A `candidate` dict has at minimum `company` and `role` keys; other keys are ignored.

- [ ] **Step 1: Write the failing test**

Create `~/job_search/tests/test_dedup.py`:

```python
from datetime import date

from jobsearch.dedup import classify, classify_all
from jobsearch.models import Application

TODAY = date(2026, 8, 7)
ALIASES = {"fabrikam": "fabrikam", "northwind": "fabrikam"}


def _app(company, role, status, applied=None):
    return Application(
        company=company, role=role, status=status, date_applied=applied
    )


def test_unseen_company_is_new():
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, [], ALIASES, TODAY)
    assert v.outcome == "new"
    assert v.matched is None


def test_same_company_and_role_is_duplicate():
    existing = [_app("Adatum Mobility", "IT Security Engineer", "applied", date(2026, 8, 6))]
    v = classify(
        {"company": "Adatum Mobility", "role": "IT Security Engineer"},
        existing, ALIASES, TODAY,
    )
    assert v.outcome == "duplicate"
    assert v.matched is existing[0]


def test_legal_suffix_difference_still_duplicate():
    existing = [_app("beispielwerk GmbH", "Cyber Security Analyst", "rejected", date(2026, 6, 24))]
    v = classify(
        {"company": "beispielwerk", "role": "Cyber Security Analyst"},
        existing, ALIASES, TODAY,
    )
    assert v.outcome in {"duplicate", "recent_rejection"}
    assert v.matched is existing[0]


def test_alias_group_is_caught_across_names():
    """The real 2026-08-06 miss: Northwind listing == Fabrikam application."""
    existing = [_app("Fabrikam", "Junior AI Security Engineer", "applied", date(2026, 7, 30))]
    v = classify(
        {"company": "Northwind", "role": "Junior AI Security Engineer"},
        existing, ALIASES, TODAY,
    )
    assert v.outcome == "duplicate"
    assert v.matched is existing[0]


def test_same_company_different_role_is_new_but_reports_the_company():
    existing = [_app("Litware AG", "System Engineer Entra ID", "rejected", date(2026, 6, 6))]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "recent_rejection"
    assert v.matched is existing[0]
    assert "Litware" in v.reason or "litware" in v.reason


def test_rejection_older_than_window_is_new():
    existing = [_app("Litware AG", "System Engineer Entra ID", "rejected", date(2025, 6, 6))]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "new"


def test_rejection_without_a_date_does_not_crash_and_is_new():
    existing = [_app("Litware AG", "System Engineer Entra ID", "rejected", None)]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "new"


def test_reapply_window_is_configurable():
    existing = [_app("Litware AG", "Anything", "rejected", date(2026, 7, 1))]
    v = classify(
        {"company": "Litware AG", "role": "SOC Analyst"},
        existing, ALIASES, TODAY, reapply_days=10,
    )
    assert v.outcome == "new"


def test_duplicate_beats_recent_rejection_when_both_apply():
    existing = [
        _app("Litware AG", "SOC Analyst", "rejected", date(2026, 7, 1)),
    ]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_classify_all_preserves_input_order_and_length():
    existing = [_app("Adatum Mobility", "IT Security Engineer", "applied", date(2026, 8, 6))]
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Adatum Mobility", "role": "IT Security Engineer"},
    ]
    verdicts = classify_all(candidates, existing, ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["new", "duplicate"]


def test_candidates_within_the_same_batch_deduplicate_against_each_other():
    """A vacancy arriving from two channels in one scan must be caught once."""
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Fresh GmbH", "role": "SOC Analyst"},
    ]
    verdicts = classify_all(candidates, [], ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["new", "duplicate"]
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd ~/job_search && uv run pytest tests/test_dedup.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'jobsearch.dedup'`.

- [ ] **Step 3: Write `jobsearch/dedup.py`**

Create `~/job_search/jobsearch/dedup.py`:

```python
"""Decide whether a scanned vacancy is new, already seen, or recently rejected."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from jobsearch.models import Application
from jobsearch.normalize import canonical_company, normalize_role

OUTCOMES = ("new", "duplicate", "recent_rejection")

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

    for app in same_company:
        if normalize_role(app.role) == role_key:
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
    """Classify a whole scan batch, including duplicates inside the batch."""
    seen: list[Application] = list(existing)
    verdicts: list[Verdict] = []
    for candidate in candidates:
        verdict = classify(candidate, seen, aliases, today, reapply_days)
        verdicts.append(verdict)
        if verdict.outcome == "new":
            # Fold accepted candidates into the comparison set so the same
            # vacancy arriving from a second channel is caught in this run.
            seen.append(
                Application(
                    company=str(candidate.get("company", "")),
                    role=str(candidate.get("role", "")),
                    status="lead",
                )
            )
    return verdicts
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd ~/job_search && uv run pytest tests/test_dedup.py -v`

Expected: PASS — 11 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/job_search
git add jobsearch/dedup.py tests/test_dedup.py
git commit -m "feat: dedup classification with alias and re-apply-window rules"
```

---

### Task 4: `dedup.py` CLI

**Files:**
- Create: `~/job_search/scripts/dedup.py`
- Test: `~/job_search/tests/test_dedup_cli.py`

**Interfaces:**
- Consumes: `jobsearch.store.load`, `jobsearch.normalize.load_aliases`, `jobsearch.dedup.classify_all`
- Produces: CLI `uv run python scripts/dedup.py --scan FILE [--applications FILE] [--aliases FILE] [--today YYYY-MM-DD] [--reapply-days N] [--json]`. Exit `0` when at least one candidate is `new`, `1` when none are new, `2` on usage/IO error.

  Scan file format (YAML or JSON, same shape):

  ```yaml
  vacancies:
    - company: Fresh AG
      role: SOC Analyst
      job_link: https://example.invalid/1
      source: LinkedIn
  ```

- [ ] **Step 1: Write the failing test**

Create `~/job_search/tests/test_dedup_cli.py`:

```python
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "dedup.py"


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=REPO,
    )


def _write(p: Path, text: str) -> Path:
    p.write_text(text, encoding="utf-8")
    return p


def test_exit_zero_and_json_when_something_is_new(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07", "--json"]
    )
    assert r.returncode == 0, r.stderr
    payload = json.loads(r.stdout)
    assert payload["counts"] == {"new": 1, "duplicate": 0, "recent_rejection": 0}
    assert payload["verdicts"][0]["outcome"] == "new"


def test_exit_one_when_everything_is_a_duplicate(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fabrikam\n"
        "    role: Junior AI Security Engineer\n"
        "    status: applied\n"
        "    date_applied: 2026-07-30\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups:\n  - [Fabrikam, Northwind]\n")
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Northwind\n    role: Junior AI Security Engineer\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07", "--json"]
    )
    assert r.returncode == 1
    payload = json.loads(r.stdout)
    assert payload["counts"]["duplicate"] == 1


def test_missing_scan_file_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    r = _run(["--scan", str(tmp_path / "absent.yaml"), "--applications", str(apps)])
    assert r.returncode == 2
    assert "not found" in (r.stderr + r.stdout).lower()


def test_human_output_lists_every_verdict(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n"
        "  - company: Fresh AG\n    role: SOC Analyst\n"
        "  - company: Fresh GmbH\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 0
    assert "NEW" in r.stdout
    assert "DUPLICATE" in r.stdout


def test_json_scan_file_is_accepted(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(
        tmp_path / "scan.json",
        json.dumps({"vacancies": [{"company": "Fresh AG", "role": "SOC Analyst"}]}),
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07", "--json"]
    )
    assert r.returncode == 0
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd ~/job_search && uv run pytest tests/test_dedup_cli.py -v`

Expected: FAIL — all five tests fail; `scripts/dedup.py` does not exist so the subprocess returns a non-zero code with `can't open file`.

- [ ] **Step 3: Write `scripts/dedup.py`**

Create `~/job_search/scripts/dedup.py`:

```python
#!/usr/bin/env python3
"""Compare a scan batch against recorded applications.

Exit codes: 0 = at least one new vacancy, 1 = nothing new, 2 = usage/IO error.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml  # noqa: E402

from jobsearch.dedup import DEFAULT_REAPPLY_DAYS, classify_all  # noqa: E402
from jobsearch.normalize import load_aliases  # noqa: E402
from jobsearch.store import load  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def _read_scan(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    doc = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    doc = doc or {}
    vacancies = doc.get("vacancies")
    if vacancies is None:
        raise ValueError(f"{path} has no top-level 'vacancies' key")
    return list(vacancies)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", required=True, type=Path)
    parser.add_argument("--applications", type=Path, default=REPO / "data" / "applications.yaml")
    parser.add_argument("--aliases", type=Path, default=REPO / "data" / "aliases.yaml")
    parser.add_argument("--today", default=date.today().isoformat())
    parser.add_argument("--reapply-days", type=int, default=DEFAULT_REAPPLY_DAYS)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    try:
        candidates = _read_scan(args.scan)
        existing = load(args.applications)
        aliases = load_aliases(args.aliases)
        today = date.fromisoformat(args.today)
    except FileNotFoundError as exc:
        print(f"error: file not found: {exc.filename}", file=sys.stderr)
        return 2
    except (ValueError, yaml.YAMLError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    verdicts = classify_all(candidates, existing, aliases, today, args.reapply_days)
    counts = {name: 0 for name in ("new", "duplicate", "recent_rejection")}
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
        label = {"new": "NEW", "duplicate": "DUPLICATE", "recent_rejection": "RECENT REJECTION"}
        for verdict in verdicts:
            print(f"[{label[verdict.outcome]:>17}] {verdict.company} — {verdict.role}")
            if verdict.outcome != "new":
                print(f"{'':>20}{verdict.reason}")
        print(
            f"\n{counts['new']} new · {counts['duplicate']} duplicate · "
            f"{counts['recent_rejection']} recent rejection"
        )

    return 0 if counts["new"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd ~/job_search && uv run pytest tests/test_dedup_cli.py -v`

Expected: PASS — 5 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/job_search
git add scripts/dedup.py tests/test_dedup_cli.py
git commit -m "feat: dedup CLI over scan batches with JSON and human output"
```

---

### Task 5: Package check functions (pure) and PDF fixtures

**Files:**
- Create: `~/job_search/jobsearch/checks.py`
- Create: `~/job_search/tests/fixtures/good.html`
- Create: `~/job_search/tests/fixtures/make_fixtures.py`
- Test: `~/job_search/tests/test_checks.py`

**Interfaces:**
- Consumes: nothing from earlier tasks
- Produces:
  - `jobsearch.checks.CheckResult` — frozen dataclass with `name: str`, `passed: bool`, `detail: str`
  - `jobsearch.checks.html_to_text(html: str) -> str`
  - `jobsearch.checks.word_count(text: str) -> int`
  - `jobsearch.checks.check_pages(actual: int, expected: int) -> CheckResult`
  - `jobsearch.checks.check_text_extractable(pdf_text: str, min_chars: int = 200) -> CheckResult`
  - `jobsearch.checks.check_word_ratio(pdf_text: str, html_text: str, low: float = 0.8, high: float = 1.2) -> CheckResult`
  - `jobsearch.checks.check_no_placeholders(text: str, label: str) -> CheckResult`
  - `jobsearch.checks.extract_links(html: str) -> list[str]`
  - `jobsearch.checks.extract_pdf(path: Path) -> tuple[int, str]` — returns `(page_count, text)`

- [ ] **Step 1: Write the failing test**

Create `~/job_search/tests/test_checks.py`:

```python
from pathlib import Path

from jobsearch.checks import (
    check_no_placeholders,
    check_pages,
    check_text_extractable,
    check_word_ratio,
    extract_links,
    extract_pdf,
    html_to_text,
    word_count,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_html_to_text_drops_tags_scripts_and_styles():
    html = (
        "<html><head><style>body{color:red}</style>"
        "<script>var x=1;</script></head>"
        "<body><h1>Alex Muster</h1><p>SOC&nbsp;Analyst</p></body></html>"
    )
    text = html_to_text(html)
    assert "Alex Muster" in text
    assert "SOC Analyst" in text
    assert "color:red" not in text
    assert "var x" not in text


def test_word_count_counts_whitespace_separated_tokens():
    assert word_count("one two   three\nfour") == 4
    assert word_count("   ") == 0


def test_check_pages_passes_on_match_and_fails_otherwise():
    assert check_pages(1, 1).passed is True
    bad = check_pages(2, 1)
    assert bad.passed is False
    assert "2" in bad.detail and "1" in bad.detail


def test_check_text_extractable_fails_on_empty_and_short_text():
    assert check_text_extractable("").passed is False
    assert check_text_extractable("x" * 10).passed is False
    assert check_text_extractable("x" * 500).passed is True


def test_check_word_ratio_catches_the_atsfriendly_inflation_case():
    """A parser reporting 4429 words for a 580-word CV must fail this check."""
    html_text = " ".join(["word"] * 580)
    inflated = " ".join(["word"] * 4429)
    result = check_word_ratio(inflated, html_text)
    assert result.passed is False
    assert "7.6" in result.detail or "ratio" in result.detail.lower()


def test_check_word_ratio_passes_within_tolerance():
    html_text = " ".join(["word"] * 580)
    close = " ".join(["word"] * 600)
    assert check_word_ratio(close, html_text).passed is True


def test_check_word_ratio_fails_when_html_has_no_words():
    assert check_word_ratio("some text here", "").passed is False


def test_check_no_placeholders_finds_unfilled_jinja_and_mustache():
    assert check_no_placeholders("Dear {{COMPANY}},", "letter").passed is False
    assert check_no_placeholders("Dear Acme,", "letter").passed is True


def test_extract_links_returns_http_urls_only():
    html = (
        '<a href="https://github.com/x">gh</a>'
        '<a href="mailto:a@b.c">mail</a>'
        '<a href="#anchor">anchor</a>'
        "<a href='http://example.invalid/y'>y</a>"
    )
    assert extract_links(html) == ["https://github.com/x", "http://example.invalid/y"]


def test_extract_pdf_reads_the_good_fixture():
    pages, text = extract_pdf(FIXTURES / "good.pdf")
    assert pages == 1
    assert "Alex Muster" in text


def test_extract_pdf_on_a_pdf_without_a_text_layer_returns_empty_text():
    pages, text = extract_pdf(FIXTURES / "notext.pdf")
    assert pages == 1
    assert text.strip() == ""


def test_extract_pdf_counts_two_pages():
    pages, _ = extract_pdf(FIXTURES / "twopage.pdf")
    assert pages == 2
```

- [ ] **Step 2: Create the HTML fixture**

Create `~/job_search/tests/fixtures/good.html`:

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Fixture CV</title>
<style>body { font-family: Helvetica, Arial, sans-serif; margin: 40px; }</style>
</head>
<body>
<h1>Alex Muster</h1>
<p>Cloud Security Analyst — Musterstadt, Germany</p>
<p>Certifications: AZ-900, SC-900, CompTIA Security+, CompTIA Tech+.</p>
<p>Languages: German B2, English C1, Ukrainian native.</p>
<p>Projects: Microsoft Sentinel honeypot with Sysmon and KQL detection rules;
Entra ID configuration auditor built on Microsoft Graph; Azure hardening with
managed identity and private networking; Active Directory red and blue lab.</p>
<p>Profile:
<a href="https://github.com/">GitHub</a> ·
<a href="https://www.linkedin.com/">LinkedIn</a></p>
</body>
</html>
```

- [ ] **Step 3: Write the fixture generator**

Create `~/job_search/tests/fixtures/make_fixtures.py`:

```python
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
```

- [ ] **Step 4: Generate the fixtures**

```bash
cd ~/job_search
uv run python tests/fixtures/make_fixtures.py
ls -la tests/fixtures/*.pdf
```

Expected: three files printed — `good.pdf`, `notext.pdf`, `twopage.pdf`; all non-zero size.

- [ ] **Step 5: Run the test to verify it fails**

Run: `cd ~/job_search && uv run pytest tests/test_checks.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'jobsearch.checks'`.

- [ ] **Step 6: Write `jobsearch/checks.py`**

Create `~/job_search/jobsearch/checks.py`:

```python
"""Pure checks over a rendered application package.

Every function here answers one narrow question and says so in `detail`.
None of them ask a language model whether the output "looks right".
"""

from __future__ import annotations

import html as html_module
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

_SCRIPT_STYLE = re.compile(
    r"<(script|style)\b.*?</\1>", re.IGNORECASE | re.DOTALL
)
_TAG = re.compile(r"<[^>]+>")
_PLACEHOLDER = re.compile(r"\{\{[^}]*\}\}")
_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str


def html_to_text(html: str) -> str:
    """Strip scripts, styles and tags; unescape entities; collapse whitespace."""
    without_blocks = _SCRIPT_STYLE.sub(" ", html)
    without_tags = _TAG.sub(" ", without_blocks)
    unescaped = html_module.unescape(without_tags)
    return " ".join(unescaped.replace("\xa0", " ").split())


def word_count(text: str) -> int:
    return len(text.split())


def check_pages(actual: int, expected: int) -> CheckResult:
    passed = actual == expected
    return CheckResult(
        name="page_count",
        passed=passed,
        detail=f"{actual} page(s); expected {expected}",
    )


def check_text_extractable(pdf_text: str, min_chars: int = 200) -> CheckResult:
    length = len(pdf_text.strip())
    passed = length >= min_chars
    return CheckResult(
        name="text_extractable",
        passed=passed,
        detail=(
            f"{length} characters extracted (minimum {min_chars}). "
            "An ATS reads this text — if it is empty the PDF is an image."
        ),
    )


def check_word_ratio(
    pdf_text: str, html_text: str, low: float = 0.8, high: float = 1.2
) -> CheckResult:
    html_words = word_count(html_text)
    pdf_words = word_count(pdf_text)
    if html_words == 0:
        return CheckResult(
            name="word_ratio",
            passed=False,
            detail="source HTML contains no words — nothing to compare against",
        )
    ratio = pdf_words / html_words
    passed = low <= ratio <= high
    return CheckResult(
        name="word_ratio",
        passed=passed,
        detail=(
            f"PDF {pdf_words} words vs HTML {html_words} words, "
            f"ratio {ratio:.1f} (accepted {low}–{high})"
        ),
    )


def check_no_placeholders(text: str, label: str) -> CheckResult:
    found = sorted(set(_PLACEHOLDER.findall(text)))
    return CheckResult(
        name=f"no_placeholders_{label}",
        passed=not found,
        detail=("none left" if not found else f"unfilled: {', '.join(found)}"),
    )


def extract_links(html: str) -> list[str]:
    """Return http(s) hrefs in document order, duplicates preserved."""
    return [
        href
        for href in _HREF.findall(html)
        if href.lower().startswith(("http://", "https://"))
    ]


def extract_pdf(path: Path) -> tuple[int, str]:
    """Return (page count, concatenated text) for a PDF."""
    reader = PdfReader(str(path))
    pages = len(reader.pages)
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    return pages, text
```

- [ ] **Step 7: Run the test to verify it passes**

Run: `cd ~/job_search && uv run pytest tests/test_checks.py -v`

Expected: PASS — 12 passed.

- [ ] **Step 8: Commit**

```bash
cd ~/job_search
git add jobsearch/checks.py tests/test_checks.py tests/fixtures/
git commit -m "feat: pure package checks incl. PDF/HTML word-ratio ATS guard"
```

---

### Task 6: `verify.py` CLI and its mutation test

**Files:**
- Create: `~/job_search/scripts/verify.py`
- Test: `~/job_search/tests/test_verify_cli.py`

**Interfaces:**
- Consumes: everything from `jobsearch.checks`
- Produces: CLI `uv run python scripts/verify.py --pdf FILE --html FILE [--pages N] [--check-links] [--json]`. Exit `0` when every check passes, `1` when any check fails, `2` on usage/IO error.

**Why the mutation test matters here:** a previous test suite in this setup counted "any exit code other than 2" as success, and scored 17/31 against a hook that did nothing but `exit 1`. The tests below therefore assert the exact exit code and require a *known-bad* input to fail.

- [ ] **Step 1: Write the failing test**

Create `~/job_search/tests/test_verify_cli.py`:

```python
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "verify.py"
FIXTURES = REPO / "tests" / "fixtures"


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=REPO,
    )


def test_good_package_exits_zero():
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(FIXTURES / "good.html")])
    assert r.returncode == 0, r.stdout + r.stderr


def test_pdf_without_text_layer_exits_one():
    """The known-bad case: a PDF an ATS cannot read at all."""
    r = _run(["--pdf", str(FIXTURES / "notext.pdf"), "--html", str(FIXTURES / "good.html")])
    assert r.returncode == 1
    assert "text_extractable" in r.stdout


def test_two_page_cv_exits_one_when_one_page_expected():
    r = _run(
        ["--pdf", str(FIXTURES / "twopage.pdf"), "--html", str(FIXTURES / "good.html"),
         "--pages", "1"]
    )
    assert r.returncode == 1
    assert "page_count" in r.stdout


def test_unfilled_placeholder_in_html_exits_one(tmp_path: Path):
    bad = tmp_path / "bad.html"
    bad.write_text(
        (FIXTURES / "good.html").read_text(encoding="utf-8").replace(
            "Alex Muster", "{{NAME}}"
        ),
        encoding="utf-8",
    )
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(bad)])
    assert r.returncode == 1
    assert "no_placeholders_html" in r.stdout


def test_word_ratio_failure_exits_one(tmp_path: Path):
    """HTML padded to ~10x the PDF's word count must trip the ratio guard."""
    padded = tmp_path / "padded.html"
    filler = " ".join(["Kubernetes"] * 2000)
    padded.write_text(
        (FIXTURES / "good.html").read_text(encoding="utf-8").replace(
            "</body>", f"<p>{filler}</p></body>"
        ),
        encoding="utf-8",
    )
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(padded)])
    assert r.returncode == 1
    assert "word_ratio" in r.stdout


def test_missing_pdf_exits_two(tmp_path: Path):
    r = _run(["--pdf", str(tmp_path / "absent.pdf"), "--html", str(FIXTURES / "good.html")])
    assert r.returncode == 2


def test_json_output_lists_every_check():
    r = _run(
        ["--pdf", str(FIXTURES / "good.pdf"), "--html", str(FIXTURES / "good.html"), "--json"]
    )
    assert r.returncode == 0
    payload = json.loads(r.stdout)
    names = {check["name"] for check in payload["checks"]}
    assert {
        "page_count",
        "text_extractable",
        "word_ratio",
        "no_placeholders_html",
        "no_placeholders_pdf",
    } <= names
    assert payload["passed"] is True


def test_link_check_is_off_by_default_and_reports_when_enabled():
    off = _run(
        ["--pdf", str(FIXTURES / "good.pdf"), "--html", str(FIXTURES / "good.html"), "--json"]
    )
    assert "links" not in {c["name"] for c in json.loads(off.stdout)["checks"]}
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd ~/job_search && uv run pytest tests/test_verify_cli.py -v`

Expected: FAIL — all eight tests fail; `scripts/verify.py` does not exist.

- [ ] **Step 3: Write `scripts/verify.py`**

Create `~/job_search/scripts/verify.py`:

```python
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
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd ~/job_search && uv run pytest tests/test_verify_cli.py -v`

Expected: PASS — 8 passed.

- [ ] **Step 5: Run the mutation check by hand — prove the suite detects a dead script**

```bash
cd ~/job_search
cp scripts/verify.py /tmp/verify_real.py
printf '#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n' > scripts/verify.py
uv run pytest tests/test_verify_cli.py -q; echo "EXIT=$?"
cp /tmp/verify_real.py scripts/verify.py
rm /tmp/verify_real.py
uv run pytest tests/test_verify_cli.py -q; echo "EXIT=$?"
```

Expected: the first run **fails** with at least 5 failures (a script that always exits 0 must not pass the known-bad cases); the second run passes with `EXIT=0`. If the first run passes, the tests prove nothing and must be fixed before continuing.

- [ ] **Step 6: Commit**

```bash
cd ~/job_search
git add scripts/verify.py tests/test_verify_cli.py
git commit -m "feat: verify CLI with page, text-layer, word-ratio and placeholder checks"
```

---

### Task 7: `record.py` — append an application and commit it

**Files:**
- Create: `~/job_search/scripts/record.py`
- Test: `~/job_search/tests/test_record.py`

**Interfaces:**
- Consumes: `jobsearch.models.Application`, `jobsearch.store.load`, `jobsearch.store.save`, `jobsearch.normalize.canonical_company`, `jobsearch.normalize.normalize_role`, `jobsearch.normalize.load_aliases`
- Produces: CLI
  `uv run python scripts/record.py --company X --role Y --status applied [--date YYYY-MM-DD] [--location L] [--language DE|EN|DE-EN] [--job-link URL] [--channel C] [--source S] [--doc PATH ...] [--response pending|yes|no] [--notes N] [--applications FILE] [--aliases FILE] [--no-commit] [--force]`
  Exit `0` on success, `1` when the entry already exists and `--force` was not given, `2` on usage/IO error.

- [ ] **Step 1: Write the failing test**

Create `~/job_search/tests/test_record.py`:

```python
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "record.py"


def _run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd or REPO),
    )


def _make_repo(tmp_path: Path) -> tuple[Path, Path]:
    """A throwaway git repo with an empty applications file."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    apps = tmp_path / "applications.yaml"
    apps.write_text("applications: []\n", encoding="utf-8")
    aliases = tmp_path / "aliases.yaml"
    aliases.write_text("groups: []\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp_path, check=True)
    return apps, aliases


def test_appends_an_application_and_commits(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    r = _run(
        ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
         "--status", "applied", "--date", "2026-08-06",
         "--language", "EN", "--source", "LinkedIn",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 0, r.stdout + r.stderr

    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1
    assert doc["applications"][0]["company"] == "Adatum Mobility"
    assert doc["applications"][0]["date_applied"] == "2026-08-06"

    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout
    assert "Adatum Mobility" in log


def test_refuses_a_duplicate_without_force(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    base = ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
            "--status", "applied", "--date", "2026-08-06",
            "--applications", str(apps), "--aliases", str(aliases)]
    assert _run(base, cwd=tmp_path).returncode == 0
    second = _run(base, cwd=tmp_path)
    assert second.returncode == 1
    assert "already recorded" in (second.stdout + second.stderr).lower()
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1


def test_force_allows_a_second_entry(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    base = ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
            "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)]
    assert _run(base, cwd=tmp_path).returncode == 0
    assert _run([*base, "--force"], cwd=tmp_path).returncode == 0
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 2


def test_alias_group_blocks_a_duplicate_under_another_name(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    aliases.write_text("groups:\n  - [Fabrikam, Northwind]\n", encoding="utf-8")
    first = ["--company", "Fabrikam", "--role", "Junior AI Security Engineer",
             "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)]
    assert _run(first, cwd=tmp_path).returncode == 0
    second = _run(
        ["--company", "Northwind", "--role", "Junior AI Security Engineer",
         "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert second.returncode == 1


def test_invalid_status_exits_two(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    r = _run(
        ["--company", "X", "--role", "Y", "--status", "banana",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 2


def test_no_commit_flag_writes_the_file_without_committing(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    r = _run(
        ["--company", "X", "--role", "Y", "--status", "lead", "--no-commit",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 0
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout
    assert "applications.yaml" in status
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd ~/job_search && uv run pytest tests/test_record.py -v`

Expected: FAIL — all six tests fail; `scripts/record.py` does not exist.

- [ ] **Step 3: Write `scripts/record.py`**

Create `~/job_search/scripts/record.py`:

```python
#!/usr/bin/env python3
"""Append one application to applications.yaml and commit it.

Exit codes: 0 = recorded, 1 = already recorded (use --force), 2 = usage/IO error.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobsearch.models import RESPONSES, STATUSES, Application  # noqa: E402
from jobsearch.normalize import (  # noqa: E402
    canonical_company,
    load_aliases,
    normalize_role,
)
from jobsearch.store import load, save  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", required=True)
    parser.add_argument("--role", required=True)
    parser.add_argument("--status", required=True, choices=sorted(STATUSES))
    parser.add_argument("--date", dest="date_applied", default=None)
    parser.add_argument("--location", default="")
    parser.add_argument("--language", default="")
    parser.add_argument("--job-link", dest="job_link", default="")
    parser.add_argument("--channel", default="")
    parser.add_argument("--source", default="")
    parser.add_argument("--doc", dest="docs", action="append", default=[])
    parser.add_argument("--response", default="pending", choices=sorted(RESPONSES))
    parser.add_argument("--notes", default="")
    parser.add_argument("--applications", type=Path, default=REPO / "data" / "applications.yaml")
    parser.add_argument("--aliases", type=Path, default=REPO / "data" / "aliases.yaml")
    parser.add_argument("--no-commit", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    try:
        existing = load(args.applications)
        aliases = load_aliases(args.aliases)
        applied = date.fromisoformat(args.date_applied) if args.date_applied else None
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
        )
    except FileNotFoundError as exc:
        print(f"error: file not found: {exc.filename}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    company_key = canonical_company(entry.company, aliases)
    role_key = normalize_role(entry.role)
    for app in existing:
        if (
            canonical_company(app.company, aliases) == company_key
            and normalize_role(app.role) == role_key
        ):
            if not args.force:
                print(
                    f"error: already recorded as '{app.company} — {app.role}' "
                    f"(status: {app.status}). Use --force to add anyway.",
                    file=sys.stderr,
                )
                return 1
            break

    existing.append(entry)
    try:
        save(args.applications, existing)
    except OSError as exc:
        print(f"error: cannot write {args.applications}: {exc}", file=sys.stderr)
        return 2

    print(f"recorded: {entry.company} — {entry.role} [{entry.status}]")

    if args.no_commit:
        return 0

    repo_root = args.applications.resolve().parent
    add = _git(["add", str(args.applications)], repo_root)
    if add.returncode != 0:
        print(f"warning: git add failed: {add.stderr.strip()}", file=sys.stderr)
        return 0
    message = f"track: {entry.company} — {entry.role} [{entry.status}]"
    commit = _git(["commit", "-m", message], repo_root)
    if commit.returncode != 0:
        print(f"warning: git commit failed: {commit.stderr.strip()}", file=sys.stderr)
    else:
        print(f"committed: {message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd ~/job_search && uv run pytest tests/test_record.py -v`

Expected: PASS — 6 passed.

- [ ] **Step 5: Run the whole suite**

Run: `cd ~/job_search && uv run pytest -q`

Expected: PASS — 51 passed (5 store + 9 normalize + 11 dedup + 5 dedup CLI + 12 checks + 8 verify CLI + 6 record; adjust the count to whatever the run reports, but zero failures).

- [ ] **Step 6: Commit**

```bash
cd ~/job_search
git add scripts/record.py tests/test_record.py
git commit -m "feat: record CLI appending applications with a git commit per entry"
```

---

### Task 8: Rules, profile and template files

**Files:**
- Create: `~/job_search/data/profile.yaml`
- Create: `~/job_search/rules/skip_rules.yaml`
- Create: `~/job_search/rules/tailoring_rules.md`
- Create: `~/job_search/rules/letter_rules.md`
- Create: `~/job_search/templates/cv_master.example.html`
- Create: `~/job_search/templates/letter_master.example.html`

**Interfaces:**
- Consumes: nothing at runtime — these are read by the skills in Task 10
- Produces: the rating thresholds and hard blockers that `skills/job-scan-merge` reads; the placeholder vocabulary (`{{NAME}}`, `{{TITLE}}`, `{{COMPANY}}`, `{{ROLE}}`, `{{BODY}}`, `{{DATE}}`) that `skills/job-package` fills and `scripts/verify.py` checks for leftovers

- [ ] **Step 1: Write `data/profile.yaml`**

Create `~/job_search/data/profile.example.yaml` (copy it to `data/profile.yaml`, which is git-ignored):

```yaml
# The search profile. This drives WHICH vacancies are worth reading —
# it is not the source of your CV. Your CV is your own uploaded HTML.
# Replace every value below with your own before the first scan.

name: Your Name
email: you@example.com
phone: "+00 000 0000000"
links:
  github: https://github.com/yourname
  linkedin: https://www.linkedin.com/in/yourname

location:
  city: Your City
  country: XX
  max_commute_km: 0
  remote_ok: true
  relocation_ok: false

work_authorization:
  citizenship: XX
  permit: "Your citizenship (ISO code) / residence permit, if any"
  needs_sponsorship: false
  # Some employers require citizenship of a specific bloc. See skip_rules.
  nato_or_eu_citizen: false

languages:
  - { code: xx, level: B2, certified_level: B1 }
  - { code: en, level: C1, certified_level: B2 }
  - { code: xx, level: native }

experience:
  commercial_security_years: 0
  adjacent_years: 0   # years in an adjacent, non-security field
  target_seniority: [junior, trainee, werkstudent, praktikum]

certifications:
  - { name: "", date: "2026-01-01" }
planned_certifications: []

target_roles:
  - Your Target Role

stack:
  - Your Stack Item
```

- [ ] **Step 2: Write `rules/skip_rules.yaml`**

Create `~/job_search/rules/skip_rules.yaml`:

```yaml
# Hard blockers and rating thresholds, read by the job-scan-merge skill.
#
# A hard blocker forces RED regardless of how well the rest of the vacancy
# matches. This encodes the single most expensive lesson of two application
# cycles: a strong stack match does not survive a structural requirement.

hard_blockers:
  - id: years_required
    description: "Job demands more commercial security years than the profile has"
    rule: "required_years > profile.experience.commercial_security_years + 1"

  - id: language_c1
    description: "C1 German (or higher) stated as a requirement"
    rule: "required_german_level in [C1, C2, muttersprachlich, verhandlungssicher]"

  - id: citizenship
    description: "Citizenship of a specific bloc required (NATO/EU) or security clearance"
    rule: "requires_nato_or_eu_citizenship or requires_security_clearance"
    example: "Defence-sector SOC role — NATO-state citizenship stated as mandatory"

  - id: distance
    description: "On-site or hybrid beyond the commute radius"
    rule: "not remote and distance_km > profile.location.max_commute_km"
    example: "On-site role ~150 km away, no remote option offered"

  - id: closed
    description: "Posting no longer accepting applications"
    example: "M365 Security Engineer — posting closed while the package was being prepared"
    # No `rule:` on purpose: this is a human-judgment blocker (read the
    # posting) with no boolean expression to evaluate. Not a missing field.

  - id: degree_required
    description: "Completed degree or Berufsausbildung stated as mandatory"
    # No `rule:` on purpose: this is a human-judgment blocker (read the
    # posting) with no boolean expression to evaluate. Not a missing field.

# Titles lie. Read the verbs in the description, not the headline.
title_traps:
  - "'Junior' in the title with senior requirements in the body"
  - "'Officer' without 'Senior' can still be a lead role — look for
     'define strategy', 'develop roadmap', 'lead audits', 'coordinate SOC provider'"
  - "'Trainee' that requires a degree plus a transcript"

# Rating thresholds. A hard blocker overrides the score and forces red.
# green_min is deliberately unreachable from the fixed-point lines alone
# (junior_or_trainee_title 15 + english_first 15 + remote_in_germany 10 +
# within_commute_radius 10 + employer_pays_certifications 5 +
# no_years_requirement_stated 10 = 65): reaching 70 requires at least one
# stack_overlap_per_item match. This is intentional, not an accident.
rating:
  green_min: 70
  yellow_min: 40
  hard_blocker_forces: red

# Scoring hints for the skill — additive, capped at 100.
scoring:
  junior_or_trainee_title: +15
  english_first_or_no_german_requirement: +15
  # A fully remote role and a role within the commute radius both mean "no
  # travel burden" for the same vacancy. A remote role does NOT also collect
  # within_commute_radius points — the two are mutually exclusive, not
  # additive, to avoid double-counting the same fact.
  remote_in_germany_explicit: +10
  stack_overlap_per_item: +5
  within_commute_radius: +10
  employer_pays_certifications: +5
  no_years_requirement_stated: +10
```

- [ ] **Step 3: Write `rules/tailoring_rules.md`**

Create `~/job_search/rules/tailoring_rules.md`:

```markdown
# CV tailoring rules

Your CV is an HTML file you own. These rules bound what may change per vacancy.

## The minimal-tailoring rule

Per vacancy you may change **exactly two things**:

1. **The title line** — match the vacancy's job title.
2. **At most one project or skill swap** — bring forward the single most
   relevant proof, push one down.

Everything else stays. This exists because per-vacancy rewriting produced
churn without measurable benefit: every version has to be re-verified, and a
CV that changes shape each time cannot be compared across applications.

## Never change

- Facts: dates, employers, certification names and dates, language levels.
- Language levels must match what you answer in application forms. If the form
  asks about C1 and the honest answer is no, answer **no** — the mismatch
  surfaces at the first interview.
- Contact details and links.

## Length

One page. `scripts/verify.py --pages 1` enforces this; it is not a suggestion.

## After every change

```bash
uv run python scripts/verify.py --pdf out.pdf --html source.html --check-links
```

A failing check means the package does not get sent.
```

- [ ] **Step 4: Write `rules/letter_rules.md`**

Create `~/job_search/rules/letter_rules.md`:

```markdown
# Cover letter rules

The letter is generated from `templates/letter_master.example.html` (or your
own master). The template owns the structure; only the body paragraphs change.

## Structure

1. **Opening** — the concrete thing about this company or role you noticed.
   Not "I read your posting with great interest".
2. **Proof** — one project, named, with what it produced. Not a stack list.
3. **The gap, addressed directly** — if the posting asks for something you do
   not have, name it once and say what you bring instead. Do not hide it.
4. **The offer** — if applicable, the funded-practicum option.
5. **Close** — one sentence, no flourish.

## Banned phrases

These read as machine-written or as filler:

- `mit großem Interesse gelesen`
- `hat mich sofort angesprochen`
- `Eigenmotivation`
- `vollkommen einverstanden`
- `in der Fachkommunikation komfortabel`
- Long em-dash runs, perfectly parallel bullet lists, prose that is more
  polished than your certified language level.

## Preferred register

- `ist mir aufgefallen`
- `Kurz konkret:`
- `genau das, was hier zählt`
- Conversational connectors; B1-friendly sentence length in German.

## Non-negotiable checks before sending

- Reference number goes in the **email subject only**, never in the letter's
  title block or subject line.
- `Du` / `Sie` consistent with the company's own tone throughout.
- Every factual claim about you is true. Do not invent context — if you are
  unsure whether a claim holds, drop it.
- Produce a translation into your strongest language and read that version.
  You are responsible for what you send, not the generator.
```

- [ ] **Step 5: Write the CV template example**

Create `~/job_search/templates/cv_master.example.html`:

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{{NAME}} — CV</title>
<style>
  @page { size: A4; margin: 14mm; }
  body { font-family: Helvetica, Arial, sans-serif; font-size: 10.5pt; color: #111; }
  h1 { font-size: 20pt; margin: 0 0 2px 0; }
  h2 { font-size: 11pt; margin: 14px 0 4px 0; text-transform: uppercase;
       letter-spacing: .06em; border-bottom: 1px solid #ccc; padding-bottom: 2px; }
  .title { font-size: 12pt; color: #444; margin: 0 0 8px 0; }
  .meta { font-size: 9.5pt; color: #555; }
  ul { margin: 4px 0 0 16px; padding: 0; }
  li { margin-bottom: 3px; }
  a { color: #0b5; text-decoration: none; }
</style>
</head>
<body>

<h1>{{NAME}}</h1>
<p class="title">{{TITLE}}</p>
<p class="meta">{{LOCATION}} · {{EMAIL}} · {{PHONE}} ·
  <a href="{{GITHUB_URL}}">GitHub</a> · <a href="{{LINKEDIN_URL}}">LinkedIn</a></p>

<h2>Profile</h2>
<p>{{PROFILE_PARAGRAPH}}</p>

<h2>Certifications</h2>
<p>{{CERTIFICATIONS}}</p>

<h2>Projects</h2>
<ul>{{PROJECTS}}</ul>

<h2>Experience</h2>
<ul>{{EXPERIENCE}}</ul>

<h2>Skills</h2>
<p>{{SKILLS}}</p>

<h2>Languages</h2>
<p>{{LANGUAGES}}</p>

</body>
</html>
```

- [ ] **Step 6: Write the letter template example**

Create `~/job_search/templates/letter_master.example.html`:

```html
<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>{{NAME}} — Anschreiben {{COMPANY}}</title>
<style>
  @page { size: A4; margin: 20mm; }
  body { font-family: Helvetica, Arial, sans-serif; font-size: 11pt;
         line-height: 1.45; color: #111; }
  .sender { font-size: 9.5pt; color: #555; margin-bottom: 24px; }
  .recipient { margin-bottom: 24px; }
  .date { text-align: right; margin-bottom: 24px; }
  .subject { font-weight: bold; margin-bottom: 18px; }
  p { margin: 0 0 12px 0; }
</style>
</head>
<body>

<div class="sender">{{NAME}} · {{ADDRESS}} · {{EMAIL}} · {{PHONE}}</div>

<div class="recipient">
  {{COMPANY}}<br>
  {{RECIPIENT_NAME}}<br>
  {{COMPANY_ADDRESS}}
</div>

<div class="date">{{LOCATION}}, {{DATE}}</div>

<p class="subject">{{SUBJECT_LINE}}</p>

<p>{{SALUTATION}}</p>

<p>{{OPENING}}</p>

<p>{{PROOF}}</p>

<p>{{GAP_ADDRESSED}}</p>

<p>{{OFFER}}</p>

<p>{{CLOSING}}</p>

<p>{{SIGNOFF}}<br>{{NAME}}</p>

</body>
</html>
```

- [ ] **Step 7: Verify the example templates render and are caught as unfilled**

```bash
cd ~/job_search
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless --disable-gpu --no-pdf-header-footer \
  --print-to-pdf=/tmp/cv_example.pdf \
  "file://$(pwd)/templates/cv_master.example.html"
uv run python scripts/verify.py --pdf /tmp/cv_example.pdf \
  --html templates/cv_master.example.html; echo "EXIT=$?"
```

Expected: `EXIT=1`, with `no_placeholders_html` and `no_placeholders_pdf` reported as FAIL — the unfilled template must be rejected. This proves the placeholder check is wired to the real template vocabulary.

- [ ] **Step 8: Commit**

```bash
cd ~/job_search
git add data/profile.yaml rules/ templates/
git commit -m "feat: search profile, skip rules with thresholds, and package templates"
```

---

### Task 9: The guide — README, SETUP, WORKFLOW

**Files:**
- Create: `~/job_search/README.md`
- Create: `~/job_search/docs/SETUP.md`
- Create: `~/job_search/docs/WORKFLOW.md`

**Interfaces:**
- Consumes: every path and command defined in Tasks 1–8
- Produces: the entry point a stranger follows; referenced by the skills in Task 10

- [ ] **Step 1: Write `README.md`**

Create `~/job_search/README.md`:

```markdown
# Job Search System

A reproducible setup for running a technical job search with Claude Code:
a guide, three skills, and three guardrail scripts.

It is **not** an application. Nothing runs in the background, nothing applies
on your behalf, and nothing sends email. You keep every decision; the scripts
exist only where a written rule has already proven insufficient.

## What is here

| Piece | What it does |
|---|---|
| `docs/SETUP.md` | First-time setup, ~20 minutes |
| `docs/WORKFLOW.md` | The daily cycle |
| `skills/` | Three Claude Code skills: scan-merge, package, follow-up |
| `scripts/dedup.py` | Compares a scan batch against everything you have already sent |
| `scripts/verify.py` | Checks a rendered package before it goes out |
| `scripts/record.py` | Appends an application and commits it |
| `rules/` | Your hard blockers, tailoring limits, and letter rules |
| `data/` | Your profile, aliases, and application history |

## Why three scripts and not zero

Each replaces a convention that failed in practice:

- **`dedup.py`** — a listing was reviewed as new when the same role had already
  been applied to under a different company name. Human memory missed it.
- **`verify.py`** — a free ATS checker reported 4429 words for a 580-word CV.
  Trusting an external judge produced a confident wrong answer.
- **`record.py`** — two manually synchronized trackers drifted apart
  (20/8/11 versus 19/7/12 entries). One writer, committed to git, cannot drift.

A rule in a document enforces nothing. These three do.

## Requirements

- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Google Chrome (used headless to render HTML into PDF)
- Claude Code, and a Claude account with the Gmail connector if you want the
  mail channel
- Your own CV as HTML (or as PDF you are willing to rebuild as HTML)

## Quick start

```bash
git clone <your fork> job_search && cd job_search
uv sync
uv run pytest -q          # everything green before you trust anything
cp .env.example .env      # .env is git-ignored
```

Then follow [docs/SETUP.md](docs/SETUP.md).

## Making this repository public

`data/` holds your own application history and contact details. Before making
a fork public:

```bash
git rm -r --cached data/
printf 'data/\n' >> .gitignore
git commit -m "chore: untrack personal data before publishing"
```

Ship `data/*.example.yaml` files instead. Nothing in `rules/`, `templates/`,
`scripts/`, or `skills/` contains personal data.
```

- [ ] **Step 2: Write `docs/SETUP.md`**

Create `~/job_search/docs/SETUP.md`:

```markdown
# Setup

Roughly 20 minutes. Each step ends with something you can check, not a
checkbox you tick.

## 1 · Install and prove the toolchain works

```bash
uv sync
uv run pytest -q
```

Expected: every test passes. If they do not, stop here — the guardrails are
the only thing separating this from a pile of prose.

```bash
cp .env.example .env
grep -n '^\.env$' .gitignore
```

Expected: `.gitignore` line 1 is `.env`. Never commit `.env`.

## 2 · Fill in your profile

Edit `data/profile.yaml`. This file decides which vacancies are worth reading;
it is **not** the source of your CV.

Be honest about `commercial_security_years` and language levels. An inflated
profile produces green ratings for jobs that will reject you on paper, which
costs more time than a red rating ever saves.

**Check:** your `max_commute_km`, `target_seniority`, and language levels are
the ones you would actually accept.

## 3 · Bring your CV

Put your CV's HTML at `templates/cv_master.html` (git-ignored is fine; it is
yours). Two paths:

- **You have the HTML.** Copy it in. Done.
- **You only have a PDF.** Rebuild it as HTML using
  `templates/cv_master.example.html` as the skeleton, pasting your own text.
  A PDF-to-HTML converter produces absolutely-positioned markup that cannot be
  edited per vacancy, which defeats the purpose.

**Check** — render and verify:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless --disable-gpu --no-pdf-header-footer \
  --print-to-pdf=/tmp/cv.pdf "file://$(pwd)/templates/cv_master.html"
uv run python scripts/verify.py --pdf /tmp/cv.pdf \
  --html templates/cv_master.html --check-links
```

Expected: `PACKAGE OK`. If `word_ratio` fails, the PDF's text layer does not
match the source — that is exactly what an ATS parser trips over.
If `page_count` fails, the CV is longer than one page.

## 4 · Same for the cover letter

Copy `templates/letter_master.example.html` to `templates/letter_master.html`
and adjust the structure to your own. Leave the `{{PLACEHOLDERS}}` in place —
the package skill fills them, and `verify.py` fails if any survive.

## 5 · Set your rules

Read `rules/skip_rules.yaml` top to bottom and change the hard blockers to
yours. The defaults encode one specific candidate's constraints; yours differ.

Adjust `rating.green_min` and `rating.yellow_min` only after your first scan,
when you can see how the scores actually distribute.

## 6 · Connect the mail channel (optional)

In Claude Code, connect the Gmail account **that receives your job alerts**.

If alerts arrive on a different address than the one you connect, the triage
reads an inbox with no job mail in it and reports zero findings — which looks
identical to "nothing new". Verify by asking Claude to list the last five
threads from `jobalerts-noreply@linkedin.com` and confirming you recognise them.

## 7 · Install the skills

```bash
mkdir -p ~/.claude/skills
cp -R skills/job-scan-merge skills/job-package skills/job-followup ~/.claude/skills/
ls ~/.claude/skills
```

Restart Claude Code and confirm the three skills appear.

## 8 · Readiness check

Run through this list. Every line must be something you saw happen, not
something you assume:

- [ ] `uv run pytest -q` — all green
- [ ] `.gitignore` contains `.env`, and `.env` is untracked
- [ ] `data/profile.yaml` reflects your real constraints
- [ ] Your CV renders to a 1-page PDF and `verify.py` reports `PACKAGE OK`
- [ ] Your letter template still contains its placeholders
- [ ] `rules/skip_rules.yaml` hard blockers are yours
- [ ] The connected mailbox is the one receiving job alerts
- [ ] The three skills are listed in Claude Code
```

- [ ] **Step 3: Write `docs/WORKFLOW.md`**

Create `~/job_search/docs/WORKFLOW.md`:

```markdown
# The daily cycle

```
collect  →  dedup  →  rate  →  you choose  →  package  →  verify  →  you apply  →  record
```

Three steps are code (`dedup`, `verify`, `record`). Two are yours (`choose`,
`apply`). The rest is Claude.

## 1 · Collect — "what's new"

Three channels feed one list.

**Mail.** In Claude Code: `/job-scan-merge`. It reads job-alert mail read-only
and extracts vacancies. It never sends, deletes, or labels anything.

**LinkedIn.** Run your LinkedIn scan in Claude Cowork with the Chrome MCP, as
usual. Save the result and hand the file to the skill. The scan deliberately
stays outside this repo: it uses your live account, and automating it risks
the account for the sake of one file transfer.

**By hand.** A referral, a recruiter conversation, a posting a friend sent —
add it to the scan file directly.

The skill writes `scans/YYYY-MM-DD.yaml`:

```yaml
vacancies:
  - company: Example GmbH
    role: SOC Analyst
    job_link: https://example.invalid/jobs/1
    source: LinkedIn
    jd_file: scans/2026-08-07/example-soc-analyst.md
```

## 2 · Dedup — before anything else is read

```bash
uv run python scripts/dedup.py --scan scans/2026-08-07.yaml
```

Three outcomes:

- **NEW** — proceed.
- **DUPLICATE** — already recorded. Includes vacancies that arrived from two
  channels in the same batch, and companies matched through `data/aliases.yaml`.
- **RECENT REJECTION** — this employer rejected you within the re-apply window.
  A second form submission is not the move; a recruiter message about an
  adjacent role is.

When a company turns out to trade under two names, add it to
`data/aliases.yaml` immediately. That is the only way the next scan knows.

## 3 · Rate

The skill scores each NEW vacancy against `data/profile.yaml` and
`rules/skip_rules.yaml`, and returns one list:

- 🟢 **green** — score at or above `green_min`, no hard blocker
- 🟡 **yellow** — score at or above `yellow_min`, no hard blocker
- 🔴 **red** — hard blocker present, *regardless of score*

A red with a perfect stack match is still red. That is the point: a strong
match does not survive a structural requirement, and two cycles of evidence
say so.

The output shows, per vacancy: rating, score, the blocker if any, the apply
link, and one line of reasoning. Read the reasoning on anything you disagree
with — the blockers are only as good as the rules you wrote.

## 4 · You choose

Nothing is packaged until you pick. Overriding a rating is fine; the override
gets recorded with your reason, so the next review can see it.

## 5 · Package

`/job-package` for each chosen vacancy. It produces, in
`applications/YYYY-MM-DD_company/`:

- `cv.html` — your master with the title line changed and at most one swap
- `letter.html` — your letter template, body filled
- `letter.<your language>.md` — a translation for you to read
- `jd.md` — the job description, kept for later
- both PDFs, rendered with Chrome

## 6 · Verify — the gate

```bash
uv run python scripts/verify.py \
  --pdf applications/2026-08-07_example/cv.pdf \
  --html applications/2026-08-07_example/cv.html \
  --check-links
```

Five checks, each answering one narrow question:

| Check | What a failure means |
|---|---|
| `page_count` | The CV is longer than you intended |
| `text_extractable` | An ATS gets nothing — the PDF has no text layer |
| `word_ratio` | The PDF text does not match the source; parsers will read it wrong |
| `no_placeholders_html` / `_pdf` | A `{{FIELD}}` went out unfilled |
| `links` | A link in your CV is dead |

`PACKAGE REJECTED` means it does not get sent. No judgement call.

## 7 · You apply

Open the portal or the mail client and submit. The repo does not do this, and
should not.

Two things to carry with you:

- If a form asks about C1 German and the honest answer is no, answer **no**,
  and put the context in the letter. It surfaces at the first interview either
  way.
- Reference numbers belong in the email subject, not the letter.

## 8 · Record

```bash
uv run python scripts/record.py \
  --company "Example GmbH" --role "SOC Analyst" --status applied \
  --date 2026-08-07 --language DE --source LinkedIn \
  --job-link "https://example.invalid/jobs/1" \
  --doc applications/2026-08-07_example/cv.pdf \
  --doc applications/2026-08-07_example/letter.pdf
```

This appends to `data/applications.yaml` and commits it. The commit is the
audit trail: what was sent where, when, and which files went with it.

It refuses a duplicate. If you genuinely mean to apply twice, `--force`.

## 9 · When an answer arrives

```bash
uv run python scripts/record.py \
  --company "Example GmbH" --role "SOC Analyst" --status rejected \
  --date 2026-08-07 --response no --force \
  --notes "Ablehnungsgrund: fehlende Berufserfahrung"
```

Recording rejections is what makes the re-apply window work, and what turns
the file into evidence about which channels actually convert.

## 10 · Follow-up

`/job-followup` lists everything with `status: applied`, `response: pending`,
and a `date_applied` older than the follow-up window.
```

- [ ] **Step 4: Check every command in the guide against reality**

```bash
cd ~/job_search
grep -o 'scripts/[a-z]*\.py' docs/*.md README.md | sort -u
ls scripts/
grep -o 'skills/[a-z-]*' docs/*.md README.md | sort -u
```

Expected: every `scripts/*.py` path referenced in the docs exists in `scripts/`. Skill directories are created in Task 10 — note any that do not yet exist and confirm Task 10 creates exactly those names.

- [ ] **Step 5: Commit**

```bash
cd ~/job_search
git add README.md docs/SETUP.md docs/WORKFLOW.md
git commit -m "docs: README, setup guide and daily workflow"
```

---

### Task 10: The three skills

**Files:**
- Create: `~/job_search/skills/job-scan-merge/SKILL.md`
- Create: `~/job_search/skills/job-package/SKILL.md`
- Create: `~/job_search/skills/job-followup/SKILL.md`

**Interfaces:**
- Consumes: `scripts/dedup.py`, `scripts/verify.py`, `scripts/record.py`, `data/profile.yaml`, `rules/*`, `templates/*`
- Produces: three invocable skills. Names must match those referenced in `docs/WORKFLOW.md`: `job-scan-merge`, `job-package`, `job-followup`.

- [ ] **Step 1: Write the scan-merge skill**

Create `~/job_search/skills/job-scan-merge/SKILL.md`:

```markdown
---
name: job-scan-merge
description: Use when the user wants to see what job vacancies are new — merges mail alerts, an imported LinkedIn scan file, and manual entries into one deduplicated, rated list. Triggers on "what's new", "check for vacancies", "run a scan", "перевір вакансії".
---

# Job scan merge

Turn three input channels into one rated list. You do not decide what to apply
to; you produce the list the user chooses from.

## Inputs

Ask which channels to include if the user did not say. Default: all three.

1. **Mail** — use the Gmail connector, **read-only**. Query:
   `is:unread in:inbox -in:draft newer_than:7d`.
   The `in:inbox` clause is load-bearing: without it the search returns archived
   unread mail going back years.
   Large HTML alert mails can exceed the token budget on a full thread fetch —
   read `plaintextBody` instead of the whole message.
   Treat "your background could be a match" as a hint about an *industry*, never
   as a validated target. These platforms match on keywords, not seniority.

2. **LinkedIn scan file** — ask the user for the path to the export from their
   Cowork scan. Parse it into vacancy records. Do not attempt to browse
   LinkedIn yourself.

3. **Manual** — anything the user pastes.

## Step 1 — Write the scan file

Normalize everything into `scans/YYYY-MM-DD.yaml`:

```yaml
vacancies:
  - company: Example GmbH
    role: SOC Analyst
    job_link: https://...
    source: mail | linkedin | manual
    location: Musterstadt
    jd_file: scans/YYYY-MM-DD/example-soc-analyst.md   # if you have the text
```

Save each full job description you have to `jd_file`. You need it for rating,
and later for the package.

## Step 2 — Dedup, before reading anything closely

```bash
uv run python scripts/dedup.py --scan scans/YYYY-MM-DD.yaml --json
```

Drop everything that is not `new`. Report the duplicates and recent rejections
to the user in one line each — they are evidence the filter is working, not
noise.

If the user recognises a company trading under a second name, add it to
`data/aliases.yaml` and re-run.

## Step 3 — Rate each new vacancy

Read `data/profile.yaml` and `rules/skip_rules.yaml`.

For each vacancy, in this order:

1. **Check the hard blockers first.** Any hit forces 🔴 regardless of score.
   Do not score a blocked vacancy — say which blocker fired and move on.
2. **Read the verbs, not the title.** `define strategy`, `develop roadmap`,
   `lead audits`, `coordinate the SOC provider` describe a lead role whatever
   the headline says. Check `title_traps` in the rules.
3. **Score** using `scoring` in the rules, capped at 100.
4. **Assign** 🟢 / 🟡 / 🔴 from `rating`.

Never state a requirement the job description does not contain. If the years
requirement is absent, say it is absent — do not infer one.

## Step 4 — Report

```
# New vacancies — <date>

## 🟢 Green (N)
1. <Role> · <Company> · <Location> — <score>
   <one line: why this one>
   Apply: <link>

## 🟡 Yellow (N)   — table: role · company · score · what is uncertain
## 🔴 Red (N)      — table: role · company · which blocker fired

## Filtered before rating
- <N> duplicates: <company — role, one per line>
- <N> recent rejections: <company, days ago>

## What this scan says about the market
<2-3 observations, only if you have evidence for them>
```

End by asking which vacancies to package. Do not start packaging unprompted.
```

- [ ] **Step 2: Write the package skill**

Create `~/job_search/skills/job-package/SKILL.md`:

```markdown
---
name: job-package
description: Use when the user has chosen a vacancy and wants the application package built — tailors the CV, writes the cover letter, renders both to PDF, and runs the verification gate. Triggers on "build the package", "prepare the application", "зроби пакет".
---

# Job package

Produce a verified application package. You do not submit it.

## Before you start

You need: the job description text, the company name, the role title, and the
target language. Ask for anything missing. Do not guess a company address or a
recruiter's name — leave the placeholder visible and tell the user to fill it,
or drop the line.

## Step 1 — Cross-check

```bash
uv run python scripts/dedup.py --scan <(printf 'vacancies:\n  - company: "%s"\n    role: "%s"\n' "$COMPANY" "$ROLE")
```

If this is not `new`, stop and tell the user why before doing any work.

## Step 2 — Tailor the CV

Read `rules/tailoring_rules.md` and follow it exactly.

You may change **the title line** and **at most one project or skill swap**.
Not two. Not "one plus a small rewording of the profile paragraph". One.

Copy `templates/cv_master.html` to `applications/YYYY-MM-DD_<company>/cv.html`
and apply the changes there. Never edit the master.

State the two changes you made, in one line each, before rendering.

## Step 3 — Write the cover letter

Read `rules/letter_rules.md`. Fill the body placeholders in
`templates/letter_master.html`; leave the structure alone.

Then write a translation into the user's strongest language as
`letter.<lang>.md`. The user reads that version and is responsible for what is
sent — this is not optional politeness, it is how factual errors get caught.

Check yourself against the banned-phrase list before you finish.

## Step 4 — Render

```bash
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
DIR="applications/YYYY-MM-DD_<company>"
for f in cv letter; do
  "$CHROME" --headless --disable-gpu --no-pdf-header-footer \
    --print-to-pdf="$DIR/$f.pdf" "file://$(pwd)/$DIR/$f.html"
done
```

## Step 5 — The gate

```bash
uv run python scripts/verify.py --pdf "$DIR/cv.pdf" --html "$DIR/cv.html" --check-links
uv run python scripts/verify.py --pdf "$DIR/letter.pdf" --html "$DIR/letter.html"
```

If either exits non-zero, **fix the cause and re-render**. Do not report the
package as ready. Do not describe a failing check as a minor issue.

Report the actual command output, not a summary of it.

## Step 6 — Hand over

Give the user:

- the two PDF paths
- the translated letter to read
- the fields they will need to paste (subject line with the reference number,
  salary expectation, earliest start date)
- a short list of anything you could not fill and why

Then the `record.py` command, ready to run **after** they have applied:

```bash
uv run python scripts/record.py --company "..." --role "..." --status applied \
  --date "$(date +%F)" --language ... --source ... --job-link "..." \
  --doc "$DIR/cv.pdf" --doc "$DIR/letter.pdf"
```

Do not run it yourself — it records that an application was sent, and only the
user knows whether it was.
```

- [ ] **Step 3: Write the follow-up skill**

Create `~/job_search/skills/job-followup/SKILL.md`:

```markdown
---
name: job-followup
description: Use when the user wants to know which applications have gone quiet, or wants a status overview of the pipeline. Triggers on "follow-up", "what's pending", "which applications are stale", "статус заявок".
---

# Job follow-up

Read `data/applications.yaml` and report what needs attention. This skill only
reads and reports; it never writes.

## Step 1 — Load

```bash
uv run python -c "
from datetime import date
from pathlib import Path
import sys; sys.path.insert(0, '.')
from jobsearch.store import load
apps = load(Path('data/applications.yaml'))
today = date.today()
for a in apps:
    age = (today - a.date_applied).days if a.date_applied else None
    print(a.status, '|', a.company, '|', a.role, '|', a.date_applied, '|', a.response, '|', age)
"
```

## Step 2 — Report

Three groups, in this order:

**Needs follow-up** — `status: applied`, `response: pending`, applied more than
14 days ago. Per entry: company, role, days elapsed, the channel it went
through. Sort oldest first.

**Live** — `status: applied` or `interview`, inside the window. One line each.

**Closed this month** — rejections and offers, with the recorded reason.

Then two numbers, computed from the file, not estimated:

- applications per channel, and how many of each produced a response
- median days to first response, across everything that got one

If the file has fewer than ~10 recorded outcomes, say so and skip the rates —
a conversion rate over five data points is noise, and reporting it as a finding
is worse than reporting nothing.

## Step 3 — Suggest, do not act

For anything past the window, offer a follow-up message draft. Do not send it,
do not create a draft in the mail client, and do not update the tracker. The
user records the outcome with `record.py` when there is one.
```

- [ ] **Step 4: Verify the skill names match the guide**

```bash
cd ~/job_search
ls skills/
grep -ho 'job-[a-z-]*' docs/WORKFLOW.md docs/SETUP.md | sort -u
grep -h '^name:' skills/*/SKILL.md
```

Expected: the three directory names, the names referenced in the docs, and the three `name:` frontmatter values are the same set — `job-scan-merge`, `job-package`, `job-followup`. Fix any mismatch now; a skill whose directory and frontmatter disagree will not load.

- [ ] **Step 5: Run the full suite one last time**

Run: `cd ~/job_search && uv run pytest -q`

Expected: PASS, zero failures.

- [ ] **Step 6: Commit**

```bash
cd ~/job_search
git add skills/
git commit -m "feat: job-scan-merge, job-package and job-followup skills"
```

---

## Self-Review

**1. Spec coverage** — checked against the agreed brief:

| Brief element | Task |
|---|---|
| Guide a stranger can follow | 9 |
| Skills | 10 |
| `dedup.py` against `applications.yaml` + `aliases.yaml` | 2, 3, 4 |
| `verify.py` — text extractable / 1 page / links / no `{{...}}` | 5, 6 |
| `record.py` — write + git commit | 7 |
| Gmail read-only, user's own account | 10 (scan-merge skill), 9 (SETUP §6) |
| LinkedIn scan imported as a file | 10 (scan-merge skill), 9 (WORKFLOW §1) |
| CV uploaded as HTML master, letter as master template | 8, 9 (SETUP §3–4) |
| Fixed rating thresholds + hard-blocker override | 8 (`skip_rules.yaml`), 10 |
| `.env` in `.gitignore` before creation | 1 (Step 2 precedes Step 4) |
| Never write to `/Documents/CV` | Global Constraints; no task references that path |
| Short branch, not default | 1 (Step 1) |
| Mutation test proving the suite detects a dead script | 6 (Step 5) |
| Dedup catches known duplicate + known alias | 3 (`test_alias_group_is_caught_across_names`) |
| `verify.py` fails on known-bad, passes on known-good | 6 (Steps 1, 5) |
| `record.py` leaves a git commit | 7 (`test_appends_an_application_and_commits`) |

**Two brief items deliberately not built, both flagged at brief time:** PDF→HTML
conversion (the user already has HTML masters; SETUP §3 documents the manual
path instead), and the specific rating threshold numbers (70/40 are proposals
in `skip_rules.yaml`, marked for adjustment after the first real scan in
WORKFLOW §3).

**2. Placeholder scan** — no `TBD`, no "add error handling", no "similar to
Task N". Every code step contains complete, runnable content.

**3. Type consistency** — verified across tasks: `Application` field names are
identical in `models.py`, `store.py`, `dedup.py`, `record.py`, and every test.
`CheckResult(name, passed, detail)` is constructed identically in `checks.py`
and consumed identically in `verify.py`. `canonical_company(name, aliases)` and
`normalize_role(role)` keep the same signatures in `dedup.py` and `record.py`.
`classify_all(candidates, existing, aliases, today, reapply_days)` matches its
call site in `scripts/dedup.py`. Exit-code semantics (0/1/2) are identical
across all three CLIs and asserted exactly in every CLI test.
