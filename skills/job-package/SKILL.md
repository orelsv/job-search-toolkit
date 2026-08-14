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

Write a one-vacancy scan file **with your file-writing tool**, then check it:

```yaml
# scans/check.yaml
vacancies:
  - company: "<company>"
    role: "<role>"
```

```bash
uv run python scripts/dedup.py --scan scans/check.yaml
```

Do not build that file with a shell `printf` and the company name inlined.
The name comes from a job posting, which is text a stranger wrote: a value
like `Acme $(id -un) Corp` is executed by the shell before `printf` ever sees
it, and a `"` in the name silently breaks the YAML.

If this is not `new`, stop and tell the user why before doing any work.

## Step 2 — Tailor the CV

Read `rules/tailoring_rules.md` and follow it exactly.

You may change **the title line** and **at most one project or skill swap**.
Not two. Not "one plus a small rewording of the profile paragraph". One.

Copy `templates/cv_master.html` to `applications/YYYY-MM-DD_<company>/cv.html`
and apply the changes there. Never edit the master.

`<company>` is a **slug you make**, not the raw name: lower-case, letters,
digits and hyphens only. The raw name came from a posting, and `..` in it
walks the package out of `applications/` — which is the directory whose
git-ignore is the only thing keeping a tailored CV, with its real name and
address, out of the repository. The slug is also what lands in `DIR=` at
step 4, which is a shell line: a raw name carrying `$(...)` runs there.

State the two changes you made, in one line each, before rendering.

## Step 3 — Write the cover letter

Read `rules/letter_rules.md`. Fill the body placeholders in
`templates/letter_master.html`; leave the structure alone.

**Anything taken from the posting goes in as text, not as markup.** Company
name, recipient, subject line and address come from a job ad a stranger
wrote. Escape `<`, `>` and `&` before substituting. Headless Chrome runs
whatever it renders — I tested `--disable-javascript` and
`--blink-settings=scriptEnabled=false` on Chrome 151 and neither stops it, so
escaping at this step is the control, not a flag at render time. A single
`<img src="https://…">` that reaches the template beacons the moment the PDF
is produced, and the gate will not see it: `verify.py` reads `href=` only.

Then write a translation into the user's strongest language as
`letter.<lang>.md`. The user reads that version and is responsible for what is
sent — this is not optional politeness, it is how factual errors get caught.

Check yourself against the banned-phrase list before you finish.

### The placeholders

Read the vocabulary out of the templates rather than from memory — it changes
when the templates do:

```bash
grep -ohE "\{\{[A-Z_0-9]+\}\}" templates/*.html | sort -u
```

At the time of writing that is 26 fields: the CV master carries `{{NAME}}`,
`{{TITLE}}`, `{{EMAIL}}`, `{{PHONE}}`, `{{LOCATION}}`, `{{GITHUB_URL}}`,
`{{LINKEDIN_URL}}`, `{{PROFILE_PARAGRAPH}}`, `{{SKILLS}}`, `{{EXPERIENCE}}`,
`{{PROJECTS}}`, `{{CERTIFICATIONS}}`, `{{LANGUAGES}}`; the letter master adds
`{{DATE}}`, `{{ADDRESS}}`, `{{COMPANY}}`, `{{COMPANY_ADDRESS}}`,
`{{RECIPIENT_NAME}}`, `{{SALUTATION}}`, `{{SUBJECT_LINE}}`, `{{OPENING}}`,
`{{PROOF}}`, `{{OFFER}}`, `{{GAP_ADDRESSED}}`, `{{CLOSING}}`, `{{SIGNOFF}}`.

Every one must be filled or the line removed. `verify.py` fails the package on
any `{{...}}` left in either the HTML or the rendered PDF, so an unfilled field
is caught at the gate — but catching it there costs a re-render.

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

Write the directory out in full here too — `$DIR` was set in step 4's block
and shell state does not survive between tool calls:

```bash
uv run python scripts/verify.py --pdf applications/2026-08-13_example/cv.pdf \
  --html applications/2026-08-13_example/cv.html --check-links
uv run python scripts/verify.py --pdf applications/2026-08-13_example/letter.pdf \
  --html applications/2026-08-13_example/letter.html
```

If either exits non-zero, **fix the cause and re-render**. Do not report the
package as ready. Do not describe a failing check as a minor issue.

`--check-links` with no network reports that the check could not be completed
and names the reason. That is not a pass. A check that did not run is not a
check that passed.

Report the actual command output, not a summary of it.

## Step 6 — Hand over

Give the user:

- the two PDF paths
- the translated letter to read
- the fields they will need to paste (subject line with the reference number,
  salary expectation, earliest start date)
- a short list of anything you could not fill and why

Then the record, ready to run **after** they have applied.

The company name, the role and the link all come from a job advert: text a
stranger wrote. None of them may be interpolated into a command line — not even
one you merely hand over for the user to paste. Three attacks were reproduced
against the flag form this step used to carry:

- `Acme $(touch …) GmbH` ran the substitution, then recorded the name with the
  payload silently gone — nothing on screen said anything had happened.
- A name carrying one `"` injected `--force`, turning the duplicate guard's
  `exit 1` into a second recorded application.
- The same single `"` injected `--applications /somewhere/else.yaml`. The CLI
  printed `recorded:` and exited 0 while the application was written somewhere
  the user never looks. **The worst of the three: it reports success and the
  record is not there.**

Quoting the value stops none of them.

So write `record.yaml` **inside the package directory** with your file-writing
tool — never a shell heredoc, `printf` or `echo`. `applications/` is already
git-ignored. Write every path in it out in full: nothing expands a shell
variable inside a YAML file.

```yaml
company: "Example GmbH"
role: "SOC Analyst"
status: applied
date_applied: 2026-08-13
language: "DE"
source: "LinkedIn"
job_link: "https://example.invalid/jobs/1"
docs:
  - "applications/2026-08-13_example/cv.pdf"
  - "applications/2026-08-13_example/letter.pdf"
```

**Do not build this file by substituting into that template.** Write each
value as data with your file-writing tool. The quotes above are for reading,
not for safety: a name carrying `"` rebalances them and writes further keys
into the file — a security pass forged `response: no` that way, through a
quoted template, and the row looked completely ordinary afterwards. Only
allowlisted keys can land, so the damage is a wrong entry in your own tracker
rather than a shell — but it is the same lesson as the command line one step
above. **Escaping a stranger's text at the point where you assemble a line is
the pattern that keeps failing.** Assemble nothing; write values.

Quoting still earns its place for reading: bare `On` is both a real company
and a YAML boolean, and a name with a newline is unreadable unquoted.

`date_applied` is the day the user applies, which need not be the day you write
the file. Today's date is the honest default, and they change that one line if
they send it later. Omitting it is worse than a stale date: the row records as
`date_applied: null`, `job-followup` has no age for it, and it never comes back
up as needing a follow-up.

Then one command, whose only argument is a path you chose. **Write the path
out in full** — `$DIR` is a variable from step 4's block, and the user runs
this later, usually in a new shell, where it expands to nothing and the command
fails with `file not found: /record.yaml`:

```bash
uv run python scripts/record.py \
  --from-file applications/2026-08-13_example/record.yaml
```

Do not run it yourself — it records that an application was sent, and only the
user knows whether it was. Tell them, in the hand-over list, that
`date_applied` in that file says today: if they send it on a later day they
change that one line first, or `job-followup` starts counting early.
