# Job Search System

A reproducible setup for running a technical job search with Claude Code:
a guide, three skills, and three guardrail scripts.

It is **not** an application. Nothing runs in the background, nothing applies
on your behalf, and nothing sends email. You keep every decision; the scripts
exist only where a written rule has already proven insufficient.

## One application, end to end

```mermaid
flowchart TB
    mail["Mail alerts"] --> scan
    li["LinkedIn scan<br/>exported as a file"] --> scan
    manual["Anything you paste"] --> scan

    scan["<b>scans/DATE.yaml</b><br/>one file, all three channels"] --> dedup{"<b>dedup.py</b><br/>have I seen this?"}
    dedup -->|"duplicate or<br/>recent rejection"| stop["Stop.<br/>Nothing is written."]
    dedup -->|"new"| rate["Rate against<br/>rules/skip_rules.yaml"]

    rate --> pkg["Tailor the CV, write the letter,<br/>render both to PDF"]
    pkg --> gate{"<b>verify.py</b><br/>the gate"}
    gate -->|"PACKAGE REJECTED"| pkg
    gate -->|"PACKAGE OK"| you(["<b>You apply.</b><br/>By hand. Nothing here submits."])
    you --> rec["<b>record.py</b><br/>one git commit per entry"]
    rec -.->|"what you sent yesterday<br/>is what stops you tomorrow"| dedup

    style you fill:#fff3cd,stroke:#8a6d3b,color:#000
    style stop fill:#f8d7da,stroke:#842029,color:#000
    style gate fill:#d1e7dd,stroke:#0f5132,color:#000
    style dedup fill:#d1e7dd,stroke:#0f5132,color:#000
```

The loop is the point: what you recorded yesterday is what stops you
re-applying tomorrow. Nothing leaves the machine without passing the gate, and
nothing is recorded that you did not actually send.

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

## Start here — nothing installed yet

If you have never used a terminal, start at step 1 and do them in order. If you
already have Claude Code working, skip to [the short version](#short-version).

Steps 1–4 get the scripts running. Steps 5–7 connect the places your vacancies
and your tracker live, and **only step 6 has an order that matters** — it is
the step that costs people whole evenings.

This is what you are building, and which step builds which piece:

```mermaid
flowchart TB
    subgraph cloud["In your browser — claude.ai"]
        direction TB
        cowork["<b>Cowork</b><br/>step 7<br/><i>can drive your browser</i>"]
        conn["<b>Connectors</b><br/>step 6<br/>Notion · Gmail · Calendar"]
        linked["LinkedIn<br/>logged in as you"]
        notion["<b>Notion page</b> — step 5<br/><i>optional, somewhere to look at it</i>"]
        cowork -->|"reads results"| linked
        conn --- notion
    end

    subgraph local["On your machine"]
        direction TB
        editor["<b>VS Code</b> — step 1<br/><i>file tree + a terminal</i>"]
        cc["<b>Claude Code</b> — step 3<br/><i>cannot drive your browser</i>"]
        repo["<b>This repo</b> — steps 2 and 4<br/>scripts · rules · your data"]
        chrome["<b>Chrome, headless</b><br/><i>turns HTML into PDF</i>"]
        editor --> cc
        cc --> repo
        repo --> chrome
    end

    linked -->|"you export a file<br/>and hand it over"| repo
    conn -->|"authorize once here,<br/>then usable from Claude Code"| cc

    style cowork fill:#e7f1ff,stroke:#0d6efd,color:#000
    style cc fill:#e7f1ff,stroke:#0d6efd,color:#000
    style conn fill:#fff3cd,stroke:#8a6d3b,color:#000
    style repo fill:#d1e7dd,stroke:#0f5132,color:#000
```

**The one thing worth understanding before you start:** Claude Code works on
files on your machine and cannot open your browser; Cowork can. That is the
whole reason the LinkedIn scan happens over there and arrives here as a file —
and the reason step 6 sends you to claude.ai for Gmail instead of your
terminal.

| Step | What you set up | Do you need it? |
|---|---|---|
| 1 | A code editor (VS Code) | Optional, but do it if the terminal is new to you |
| 2 | GitHub account + your own copy of this repo | Yes |
| 3 | Claude Code | Yes — needs a **paid** Claude plan |
| 4 | Python + `uv`, then run the tests | Yes |
| 5 | A Notion page to track applications | Optional |
| 6 | Connectors (Notion, Gmail) | Optional per channel, **order matters** |
| 7 | Cowork, for the LinkedIn scan | Optional |

### 1 · A code editor

Download **Visual Studio Code** from [code.visualstudio.com](https://code.visualstudio.com)
and install it. You do not write code — you get two useful things: a file tree
you can click through, and a built-in terminal (**Terminal → New Terminal**) so
you never have to find one yourself.

Everything below is typed into that terminal, one line at a time. A line
starting with `#` is a comment: it explains the next line and is not typed.

### 2 · GitHub, and your own copy

1. Create a free account at [github.com](https://github.com).
2. Open this repository's page and click **Fork** (top right). A fork is your
   own copy — you will put your own rules and history in it, and you do not
   want that going back to anyone else's repo.
3. Copy it to your machine. Replace `YOUR-NAME` with your GitHub username:

```bash
# download your copy into a folder called job_search, then move into it
git clone https://github.com/YOUR-NAME/job-search-toolkit.git job_search
cd job_search
```

If `git` is missing, macOS offers to install it when you first run the command;
on Windows install [Git for Windows](https://git-scm.com/downloads/win).

**Before you put anything real in it**, read
[Making this repository public](#making-this-repository-public) below. It is
short, and it is the part people get wrong once and cannot undo.

### 3 · Claude Code

**Claude Code needs a paid Claude plan** — Pro, Max, Team or Enterprise. The
free claude.ai plan does not include it. That is the one requirement people
discover late.

```bash
# macOS, Linux, or Windows WSL
curl -fsSL https://claude.ai/install.sh | bash
```

```powershell
# Windows PowerShell
irm https://claude.ai/install.ps1 | iex
```

```bash
claude --version    # prints a version number if it worked
claude doctor       # read-only health check, run this if anything looks wrong
claude              # starts a session; the first run opens a browser to log in
```

Prefer not to use a terminal at all? There is a
[desktop app](https://code.claude.com/docs/en/desktop-quickstart), and a
[VS Code extension](https://code.claude.com/docs/en/vs-code) that puts Claude
Code inside the editor from step 1.

### 4 · Python, `uv`, and proof it works

[`uv`](https://docs.astral.sh/uv/) installs Python and the dependencies for
you, so this is the only tooling step.

```bash
uv sync              # sets up Python 3.12+ and the dependencies
uv run pytest -q     # expected: "91 passed"
cp .env.example .env # .env is git-ignored; never commit it
```

**Do not skip the test run.** If it does not say `91 passed`, nothing below is
trustworthy yet — the whole point of the three scripts is that they catch
mistakes, and an untested copy catches nothing.

Then follow [docs/SETUP.md](docs/SETUP.md), which walks through your CV, your
profile, and your rules.

### 5 · A Notion page for tracking (optional)

`data/applications.yaml` is already a complete record. Notion is worth adding
only if you want to *look* at it — a board you can filter, or something to show
someone. Create a free account at [notion.so](https://notion.so), make one page
called e.g. "Job Applications", and leave it empty. Claude fills it in step 6.

### 6 · Connectors — the step with an order

A connector lets Claude read your Notion or your mail directly instead of you
pasting things in. There are **two different ways** to add one, and picking the
wrong one for a given service is the classic time sink:

**Notion — add it from Claude Code directly:**

```bash
# adds the Notion connector; run `claude` afterwards and use /mcp to authorize
claude mcp add --transport http notion https://mcp.notion.com/mcp
claude mcp list    # shows: ✔ Connected / ! Needs authentication / ✘ Failed to connect
```

**Gmail and Google Calendar — you cannot do this from Claude Code.** Connect
them at **claude.ai → Customize → Connectors → `+`**, authorize in the browser,
and they then appear in Claude Code on their own. This is not a bug and not
something you can work around: those connectors only accept the redirect
address that claude.ai itself registered, so a login started from your machine
can never complete. Claude Code v2.1.162 and later tells you this in `/mcp`
instead of failing silently — older versions just showed `✘ Failed to connect`,
which reads exactly like a broken setup.

If a connector says `✘ Failed to connect`, check that one thing first before
anything else.

### 7 · Cowork, for the LinkedIn scan (optional)

Claude Code cannot drive your browser, so it cannot read LinkedIn results from
a logged-in session. **Cowork** can. It is the same agent working on files and
tools instead of code, on Pro / Max / Team / Enterprise plans, on desktop with
web and mobile in beta.

Open Claude, and in the message box choose **Cowork** instead of **Chat**.
Enable its tools from **Customize → Connectors**, or the **`+`** menu in the
chat box.

The split this repo assumes: **you scan in Cowork, export the result to a
file, and hand that file to Claude Code**, which does the deduplication, the
package and the verification. `skills/job-scan-merge/SKILL.md` expects exactly
that file and deliberately does not try to browse anything itself.

> Sources, checked 2026-08-09:
> [install & requirements](https://code.claude.com/docs/en/setup) ·
> [MCP, connector commands and the Gmail/Calendar limitation](https://code.claude.com/docs/en/mcp) ·
> [Cowork](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork) ·
> [connector UI path](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities).
> Vendor interfaces move. If a menu name here does not match what you see,
> trust the linked page, not this file.

<a name="short-version"></a>

## Requirements, short version

- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Google Chrome (used headless to render HTML into PDF)
- Claude Code on a paid plan; the Gmail connector — authorized on claude.ai —
  if you want the mail channel
- Your own CV as HTML (or as PDF you are willing to rebuild as HTML)

```bash
git clone <your fork> job_search && cd job_search
uv sync
uv run pytest -q          # everything green before you trust anything
cp .env.example .env      # .env is git-ignored
```

Then follow [docs/SETUP.md](docs/SETUP.md).

## Making this repository public

`data/profile.yaml` is already git-ignored (see `.gitignore`) — it never gets
tracked in the first place. `data/profile.example.yaml` is the tracked
placeholder template; copy it to `data/profile.yaml` and fill in your own
values (see `docs/SETUP.md`).

`data/applications.yaml` and `data/aliases.yaml` are tracked on purpose — the
application history is the point of this repo. Note what that means: **an alias
group records that you applied to one company through another**, and
`applications.yaml` records every company and date — and, since the lead
backlog, every vacancy rated 🟢/🟡 and never applied to as well, with its
score, job link, source channel and any notes. That is not sensitive in
itself, but it is a public log of what you looked at and how you rated it,
not only what you sent. Every company name
shipped here is an invented placeholder for exactly that reason. If your own
history should not be public, untrack it before pushing:

```bash
git rm --cached data/applications.yaml
printf 'data/applications.yaml\n' >> .gitignore
git commit -m "chore: untrack application history before publishing"
```

After that, pass `--no-commit` to `record.py`. Git refuses to add an ignored
path, so the commit step fails and the CLI exits 2 — the entry is still
written to the file, but there is no commit to make and no audit trail to
keep. That is the trade you are choosing when you untrack it.

Nothing in `rules/`, `templates/`, or `skills/` contains personal data by
default — check your own edits to `rules/skip_rules.yaml` before publishing,
since its hard blockers may describe your specific circumstances (a commute
radius from your home town, a citizenship you do not hold).

The one thing git makes hard to undo: **removing something already committed
takes a history rewrite**, not a later deletion. `git rm --cached` stops
tracking a file from that commit onward and leaves every earlier copy readable
in the history. Decide what is private before the first push, not after.
