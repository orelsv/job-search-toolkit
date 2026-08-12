# Design — the backlog of rated vacancies you have not applied to

Status: approved 2026-08-11

## The problem

The cycle is `collect → dedup → rate → you choose → package → verify → you apply
→ record`. Everything the toolkit remembers starts at `record`, which runs
*after* an application is sent.

A vacancy that was scanned, rated green, and then not applied to leaves no trace
at all. The scan file holds no rating and no decision; `dedup.py` compares only
against recorded applications. The vacancy reappears as `new` in the next scan
if the alert repeats, and disappears silently if it does not.

The observed cost: a watchlist carrying the line "applied to NONE of these", and
a decision to contact one recruiter that sat unexecuted for nine days while new
scans kept arriving. New finds crowd out older ones that were rated higher.

## What this adds

Rated vacancies are captured as `lead` rows and surfaced in the place the user
already looks — the scan report — with the age of the debt attached.

## A. Data

No new file. The backlog is `status: lead` rows in `data/applications.yaml`,
using a status the model already defines (`models.py:8-10`).

Three new fields on `Application`:

| Field | The question it answers |
|---|---|
| `score: int \| None` | how to sort the backlog |
| `date_seen` | how long this debt has been sitting |
| `date_last_seen` | whether the posting itself is still alive |

The two dates are not redundant. `date_seen` is the age of *your* inaction;
`date_last_seen` is evidence about the *posting*. A vacancy first seen nine days
ago and seen again today is an old debt against a live posting — the single most
actionable row in the list, and one date alone cannot express it.

The 🟢/🟡 band is **not** stored. It is recomputed from `score` and the
thresholds in `rules/skip_rules.yaml` at display time, so that editing the
thresholds re-bands the existing backlog instead of leaving stale labels behind.

One new status: `skipped` — the explicit "no" that removes a row from the
backlog.

## B. Dedup — where the feature lives or dies

`classify()` currently returns `duplicate` on any company+role match regardless
of status (`dedup.py:49-62`), and `job-scan-merge` is instructed to "Drop
everything that is not `new`" (`skills/job-scan-merge/SKILL.md:56`).

Persisting `lead` rows without changing this would make every un-applied vacancy
read as `duplicate` from the next scan onward — the backlog would become *less*
visible than it is today, where at least a repeating alert brings it back as
`new`. The feature would produce the exact failure it exists to prevent.

A fourth outcome is therefore required:

| Match | Outcome |
|---|---|
| status in {applied, rejected, interview, offer, packaged} | `duplicate` (unchanged) |
| status == `lead` | **`in_backlog`** (new) |
| status == `skipped` | `duplicate` — the user already said no |
| company rejected < 180 days ago, different role | `recent_rejection` (unchanged) |

### Precedence beats file order

`record.py` appends and does not rewrite, so applying to a backlogged vacancy
leaves **two** rows for the same company+role: the older `lead` and the newer
`applied`. The current loop returns the first match it walks
(`dedup.py:49-62`), which would report `in_backlog` for a vacancy already
applied to — a wrong answer produced by row order alone.

Classification therefore collects *every* matching row and applies a fixed
precedence: any non-lead status wins over `lead`, regardless of position in the
file. Only when `lead` is the sole match does `in_backlog` come back.

### In-batch duplicates are not backlog rows

`classify_all` folds accepted candidates back into the comparison set as
synthetic `status="lead"` rows so that one vacancy arriving from two channels in
a single scan is caught (`dedup.py:99-108`). Once `lead` means `in_backlog`,
that synthetic row would report the second sighting as "in the backlog" — a
vacancy that has never been in the backlog at all.

The synthetic `Application` is therefore removed. `classify_all` tracks the
company+role keys it has already accepted in this batch and returns `duplicate`
for a repeat, with a reason naming the batch rather than the file. The stored
backlog and the current batch are different questions and stop sharing a
representation.

### Re-sighting

Re-sighting updates `date_last_seen`. This is not cosmetic: without it the
staleness marker would claim a posting is dying while it is being advertised.

`dedup.py` does not write — it classifies, and a classifier with a side effect
on disk is a trap for the next reader. The update is performed by `record.py`,
which needs an **update path** for this: matched on company+role, restricted to
rows whose status is `lead`, touching only `score` and `date_last_seen`. This is
the narrow version of an open question carried since 2026-08-09; it is not a
general update mechanism, and no other status is updatable.

A row is stale when it has not been seen for **21 days**, expressed as a module
constant beside the existing `DEFAULT_REAPPLY_DAYS = 180` and overridable by the
same means. 21 days is a starting value, not a measurement: it will be corrected
once real postings have been observed expiring.

### Exit codes — an explicit contract change

Today: `0` something is new · `1` nothing new · `2` malformed input.

If `in_backlog` counted as "not new", a scan returning five backlog rows and zero
new vacancies would exit `1`, the skill would stop, and the backlog would be
invisible again. This is the same shape as a defect found in review on
2026-08-09, where a failure landed on an exit code that meant something else.

The contract becomes:

- `0` — **there is something to look at**: new vacancies, backlog rows, or both
- `1` — nothing at all
- `2` — malformed input (unchanged)

`2` keeps its meaning precisely because it must never be confused with an empty
result.

## C. Surfacing

- `job-scan-merge` writes a `lead` row for every 🟢/🟡 after rating, and adds a
  **"In the backlog (N)"** section to its report: role · company · score ·
  "sitting X days" (from `date_seen`) · a `stale` marker past the 21-day
  threshold. The section comes **before** new finds.
- `scripts/dedup.py --backlog` prints the same list without a scan. A flag on
  the existing script, not a new CLI file.
- `record.py` accepts `lead` and `skipped` as statuses, gains `--score`, and
  gains the narrow update path described above. `date_seen` defaults to the
  recording date; `date_applied` stays empty for a lead.

🔴 vacancies are never written. A hard blocker is a decision already made, not a
debt.

Staleness marks, it never hides. A row leaves the backlog only when the user
applies to it or explicitly skips it.

## D. Testing

TDD against fixtures. Coverage that must exist:

- a `lead` match yields `in_backlog`, not `duplicate`
- a `skipped` match yields `duplicate`
- a company+role with **both** a `lead` row and a later `applied` row yields
  `duplicate` — and the same fixture with the rows in the opposite order yields
  `duplicate` too, which is the assertion that actually tests precedence
- the update path refuses to touch a non-`lead` row
- all three exit codes, including **backlog-only → 0**, which is the regression
  this design is built around
- `date_last_seen` updates on re-sighting; `date_seen` does not
- band recomputation follows edited thresholds
- backlog ordering and the `stale` marker boundary

## Out of scope

- the 70/40 thresholds, and the arithmetic in the `skip_rules.yaml` comment that
  does not add up (65 against an actual 55) — a known defect, untouched here
- any Notion synchronisation
- `data/applications.yaml` being tracked in git while the README tells the user
  to fork a public repository, which sends a real application history to a public
  push. Named here because it affects every user; not addressed by this change.
