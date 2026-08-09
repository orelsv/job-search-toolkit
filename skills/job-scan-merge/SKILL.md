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

Exit codes: `0` there is something new · `1` nothing new · `2` the scan file is
broken. **A `2` is not an empty result.** Say the input is malformed and stop;
do not report "no new vacancies".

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
