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

Four outcomes:

- **NEW** — proceed.
- **IN BACKLOG** — you rated this before and did not apply. It carries the age
  of the debt and the score it got. Not a duplicate; not dropped.
- **DUPLICATE** — already recorded. Includes vacancies that arrived from two
  channels in the same batch, and companies matched through `data/aliases.yaml`.
- **RECENT REJECTION** — this employer rejected you within the re-apply window.
  A second form submission is not the move; a recruiter message about an
  adjacent role is.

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

Every 🟢 and 🟡 is recorded as a lead as it is rated, which is what puts it in
the backlog. A 🔴 is not: a hard blocker is a decision already made, not a debt.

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

Six checks with `--check-links`, five without it, each answering one narrow
question:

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

**The flags above are for you, typing a name you already trust.** A model
filling this in from a job advert must use `--from-file` instead: a company
name carrying `$(…)` executes, and one carrying a single `"` can inject
`--force` or redirect `--applications` so the CLI reports success while the
record lands somewhere you never look. All three were reproduced. The
`job-package` skill is written that way; this section is not the model's path.

**The file is machine-owned.** `record.py` rewrites it whole on every entry,
from the fields the model knows. Anything else you put there by hand — an
extra key like `interview_date`, or a comment — is gone after the next
recorded application, without a warning, inside a commit named after a
different company. Recoverable from git history, but you have to notice
first. Put anything extra in `--notes`, which is a real field.

It refuses a duplicate. If you genuinely mean to apply twice, `--force`.

Because the file is rewritten whole, two `record.py` processes running at once
would each write back a copy missing the other's entry — six parallel calls
landed four rows. On macOS and Linux the CLI now takes an exclusive lock for
the length of the run, so overlapping calls queue instead of overwriting each
other. **On Windows there is no such lock** (`fcntl` does not exist there):
run the calls one at a time.

## 9 · When an answer arrives

```bash
uv run python scripts/record.py \
  --company "Example GmbH" --role "SOC Analyst" --status rejected \
  --date 2026-08-07 --response no --force \
  --notes "Ablehnungsgrund: fehlende Berufserfahrung"
```

Recording rejections turns the file into evidence about which channels
actually convert, and it is what makes the re-apply window work **for other
roles at that company** — a rejection there gets flagged as
`recent_rejection` for the next 180 days.

For *the same* role it does not, and the difference matters: `record.py`
appends and only updates a narrow, lead-only path (`--seen-again`), so a
rejection on an already-`applied` row is a new append, not an update — the
original `applied` row stays. An exact company+role match is reported as
`duplicate` regardless of any later rejection, because "you already sent this"
is the more actionable fact (`jobsearch/dedup.py:33-37`). Two consequences to
know about:

- the same role at that company keeps reading as `duplicate`, not as
  `recent_rejection`
- `job-followup` selects on `status: applied` + `response: pending`, so the
  superseded row keeps showing up as needing a follow-up. `--seen-again` does
  not reach rejection rows, so add `--notes` on the rejection row and read the
  file newest-entry-wins.

## 10 · Follow-up

`/job-followup` lists everything with `status: applied`, `response: pending`,
and a `date_applied` older than the follow-up window.
