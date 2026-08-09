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
address, out of the repository.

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

```bash
uv run python scripts/verify.py --pdf "$DIR/cv.pdf" --html "$DIR/cv.html" --check-links
uv run python scripts/verify.py --pdf "$DIR/letter.pdf" --html "$DIR/letter.html"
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

Then the `record.py` command, ready to run **after** they have applied:

```bash
uv run python scripts/record.py --company "..." --role "..." --status applied \
  --date "$(date +%F)" --language ... --source ... --job-link "..." \
  --doc "$DIR/cv.pdf" --doc "$DIR/letter.pdf"
```

Do not run it yourself — it records that an application was sent, and only the
user knows whether it was.
