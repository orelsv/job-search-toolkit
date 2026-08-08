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
