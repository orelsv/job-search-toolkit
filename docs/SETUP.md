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

## 2 · Bring your CV

Put your CV's HTML at `templates/cv_master.html`. That path is git-ignored
(see `.gitignore`) — it carries your name, address and phone, and it stays
local. Two paths:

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

## 3 · Fill in your profile

`data/profile.yaml` decides which vacancies are worth reading; it is **not**
the source of your CV. It is git-ignored — your copy stays local.

```bash
cp data/profile.example.yaml data/profile.yaml
```

Most of a profile is already in the CV you just placed. Ask Claude to read
`templates/cv_master.html` and fill in `data/profile.yaml`'s
`certifications` (with dates), `languages`, `experience` (years, target
role titles), and `stack` from it.

The rest is not in any CV — it is a decision, not a history, so answer these
directly:

- How far will you travel to an office? Is remote or relocation acceptable?
  (`location.max_commute_km`, `remote_ok`, `relocation_ok`)
- Work authorization: citizenship, any permit you hold, whether you need
  sponsorship, and whether you hold citizenship of a bloc some employers
  require. (`work_authorization.*`)
- Which seniority levels will you actually accept? (`experience.target_seniority`)
- Which certifications do you plan to take next? (`planned_certifications`)

Be honest about `commercial_security_years` and language levels. An inflated
profile produces green ratings for jobs that will reject you on paper, which
costs more time than a red rating ever saves.

**Check:** your `max_commute_km`, `target_seniority`, and language levels are
the ones you would actually accept — nothing in the file is aspirational.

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
- [ ] Your CV renders to a 1-page PDF and `verify.py` reports `PACKAGE OK`
- [ ] `data/profile.yaml` reflects your real constraints
- [ ] Your letter template still contains its placeholders
- [ ] `rules/skip_rules.yaml` hard blockers are yours
- [ ] The connected mailbox is the one receiving job alerts
- [ ] The three skills are listed in Claude Code
