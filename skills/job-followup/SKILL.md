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

Fields available on each entry: `company`, `role`, `status`, `date_applied`,
`location`, `language`, `job_link`, `channel`, `source`, `docs`, `response`,
`notes`, `score`, `date_seen`, `date_last_seen`. `response` is one of
`pending` / `yes` / `no`.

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

Count only rows whose status is `applied`, `rejected`, `interview` or `offer`.
A `lead` is a vacancy you rated and never sent; a `skipped` one you declined; a
`packaged` one was prepared and not yet sent. None of the three was ever an
application, and counting them inflates the denominator of every rate on this
page — including past the threshold that is supposed to keep a rate hidden
until it means something.

If the file has fewer than ~10 recorded outcomes, say so and skip the rates —
a conversion rate over five data points is noise, and reporting it as a finding
is worse than reporting nothing.

An entry with no `date_applied` has no age. Leave it out of the medians and
list it separately rather than treating a missing date as today.

## Step 3 — Suggest, do not act

For anything past the window, offer a follow-up message draft. Do not send it,
do not create a draft in the mail client, and do not update the tracker. The
user records the outcome with `record.py` when there is one.
