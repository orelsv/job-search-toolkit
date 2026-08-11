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

Keep `new` **and** `in_backlog`. Drop `duplicate` and `recent_rejection`, and
report those to the user in one line each — they are evidence the filter is
working, not noise.

An `in_backlog` vacancy is one you rated before and never applied to. It is not
a duplicate and must never be dropped: it is the whole reason this step exists.

Exit codes: `0` there is something to look at (new, backlog, or both) · `1`
nothing at all · `2` the input is malformed. **A `2` is not an empty result.**
Say the input is malformed and stop; do not report "no new vacancies".

Then, separately, list the backlog:

```bash
uv run python scripts/dedup.py --backlog
```

Run this as its own call, never combined with `--scan` in the same invocation.
Two verified reasons: a row that is in both the backlog and today's scan gets
printed twice when `--backlog` and `--scan` run together, and `--json` mode
carries no backlog information at all — `counts.in_backlog` counts only
scanned vacancies that matched a backlog row, not rows sitting in the backlog.
With one row in the backlog and none in the scan, that count reads `0`. Two
calls, two jobs.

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
5. **Capture every 🟢 and 🟡 as a lead, before showing the user anything.**
   A 🔴 is never captured: a hard blocker is a decision already made, not a debt.

   The company name, the role title and the link all come from a job advert:
   text a stranger wrote. `$(...)` or a backtick inside one runs if it ever
   reaches a shell, and a plain `"` inside one closes the argument early and
   injects new options — quoting the value does not stop either. So none of
   these values may be interpolated into a command line. Instead, use a
   **file-writing tool** (never a shell heredoc, `printf`, or `echo`) to write
   the vacancy's fields to `scans/lead-<n>.yaml` — `scans/` is already
   git-ignored, and `<n>` is a counter you pick, never the company name:

```yaml
company: Example GmbH
role: SOC Analyst
status: lead
score: 82
job_link: https://example.invalid/jobs/1
source: linkedin
seen: 2026-08-11
```

   Then hand the file to `record.py`, which reads every field from it and
   never builds a shell string out of them:

```bash
uv run python scripts/record.py --from-file scans/lead-1.yaml --no-commit
```

   For a vacancy that came back as `in_backlog`, the same file plus `--seen-again`:

```bash
uv run python scripts/record.py --from-file scans/lead-1.yaml --seen-again --no-commit
```

   Use `--no-commit` on every call, then make **one** commit for the whole scan:

```bash
git commit -m "track: leads from the <date> scan" -- data/applications.yaml
```

   The pathspec is not optional. Without it the commit sweeps up whatever else
   is staged.

Never state a requirement the job description does not contain. If the years
requirement is absent, say it is absent — do not infer one.

## Step 4 — Report

```
# New vacancies — <date>

## 📌 In the backlog (N) — rated before, never applied to

| Role · Company | Band · score | Waiting | Posting |
|---|---|---|---|
| <role> · <company> | 🟢 82 | 9 days | last seen 1 day ago |

Sort highest score first. `scripts/dedup.py --backlog` marks a row `STALE`
itself once the posting has gone more than 21 days unseen (22+) — carry that
marker through into the Posting column; do not recompute the age yourself,
the CLI already did.

This section comes first on purpose. New finds crowd out older, better-rated
ones, which is the failure this whole feature exists to prevent.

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
