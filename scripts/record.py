#!/usr/bin/env python3
"""Append one application to applications.yaml and commit it.

Exit codes: 0 = recorded, 1 = already recorded (use --force), 2 = usage/IO error.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import replace  # noqa: E402
from datetime import date
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobsearch.models import RESPONSES, STATUSES, Application  # noqa: E402
from jobsearch.normalize import (  # noqa: E402
    canonical_company,
    load_aliases,
    normalize_role,
)
from jobsearch.store import load, save  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True
    )


try:
    import fcntl
except ImportError:  # Windows has no fcntl -- see the note in docs/WORKFLOW.md
    fcntl = None


def _one_line(text: str) -> str:
    """Flatten whitespace for a commit subject.

    A company name arrives from a job advert. One carrying a newline writes
    extra lines into the commit message -- including a second, forged
    `track: ... [applied]` line for an application that was never sent. The
    row in the file stays correct; it is the audit log that reads wrong.
    """
    return " ".join(text.split())


def _hold_exclusively(path: Path):
    """Serialise the read-modify-write of the applications file.

    This CLI rewrites the file whole, so two processes that read it at the
    same moment each write back a copy missing the other's entry. Six parallel
    calls landed four rows. The scan skill issues one call per rated vacancy
    and says nothing about ordering, so the overlap is on the ordinary path.

    Returns the open handle, which the caller keeps alive; the lock is
    released when the process exits, so a crash cannot leave one held. Opening
    for reading is enough -- `flock` does not care about the mode -- and it
    means a missing file still reaches `load()` and its exit 2 unchanged.

    On Windows there is no `fcntl` and the calls are NOT serialised.
    """
    if fcntl is None or not path.exists():
        return None
    handle = open(path, encoding="utf-8")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


# Every field a record can carry, plus `seen`, which record.py maps onto the
# two sighting dates. Anything else in the file is a mistake, not an extension.
_FROM_FILE_KEYS = frozenset(
    {
        "company", "role", "status", "date_applied", "location", "language",
        "job_link", "channel", "source", "docs", "response", "notes",
        "score", "seen",
    }
)


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that refuses a repeated key instead of silently taking the last.

    This is a SafeLoader subclass, so `yaml.load` with it is as safe as
    `yaml.safe_load` -- the loader, not the function name, is what decides.
    """


def _no_duplicate_keys(loader: _StrictLoader, node, deep: bool = False) -> dict:
    mapping: dict = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError(f"duplicate field {key!r}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicate_keys
)


def _keep_the_word(loader: _StrictLoader, node) -> str:
    """Every field in this file is a string, so leave the source text alone.

    YAML 1.1 turns eleven bare words into booleans -- `no`, `yes`, `on`,
    `off`, `true`, `false` and their capitalisations. That is right for a
    config file and wrong for every field here. `response: no` became False,
    then `False or "pending"`, and a rejection recorded as still pending, so
    job-followup chased an answer that had already arrived. `language: no` is
    Norwegian. And `company: On` is a real Zurich company that hires security
    roles -- mapping it to "yes", which is what an earlier fix did, is a
    guess at a word nobody said.

    Refusing to resolve the tag keeps the scalar as written and closes the
    class rather than the two cases somebody happened to hit.
    """
    return loader.construct_scalar(node)


_StrictLoader.add_constructor("tag:yaml.org,2002:bool", _keep_the_word)


def _read_fields(path: Path) -> dict:
    """Read a record's fields from YAML.

    This exists so that a company name, a role title or a link -- all of them
    text a stranger wrote in a job advert -- never has to be interpolated into
    a shell command by the caller. `$(...)` in a company name executes; a
    double quote in one injects an option. A file has neither problem.
    """
    doc = yaml.load(path.read_text(encoding="utf-8"), Loader=_StrictLoader) or {}
    if not isinstance(doc, dict):
        raise ValueError(f"{path} must contain a mapping, found {type(doc).__name__}")
    unknown = sorted(set(doc) - _FROM_FILE_KEYS)
    if unknown:
        raise ValueError(f"{path} has unknown field(s): {', '.join(unknown)}")
    for required in ("company", "role", "status"):
        if not doc.get(required):
            raise ValueError(f"{path} has no {required}")
    docs = doc.get("docs") or []
    if not isinstance(docs, list):
        raise ValueError(f"{path} 'docs' must be a list, found {type(docs).__name__}")
    score = doc.get("score")
    if score is not None and isinstance(score, str) and not re.fullmatch(
        r"[+-]?\d+", score.strip()
    ):
        raise ValueError(
            f"{path} 'score' must be a whole number, got {score!r}"
        )
    if score is not None and (
        isinstance(score, bool) or not isinstance(score, (int, str))
    ):
        raise ValueError(
            f"{path} 'score' must be a whole number, "
            f"got {type(score).__name__}: {score!r}"
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company")
    parser.add_argument("--role")
    parser.add_argument("--status", choices=sorted(STATUSES), default=None)
    parser.add_argument("--date", dest="date_applied", default=None)
    parser.add_argument("--location", default="")
    parser.add_argument("--language", default="")
    parser.add_argument("--job-link", dest="job_link", default="")
    parser.add_argument("--channel", default="")
    parser.add_argument("--source", default="")
    parser.add_argument("--doc", dest="docs", action="append", default=[])
    parser.add_argument("--response", default="pending", choices=sorted(RESPONSES))
    parser.add_argument("--notes", default="")
    parser.add_argument("--score", type=int, default=None)
    parser.add_argument("--seen", default=None,
                        help="date of this sighting (default: today)")
    parser.add_argument("--seen-again", dest="seen_again", action="store_true",
                        help="update an existing lead's last-seen date and score")
    parser.add_argument("--applications", type=Path, default=REPO / "data" / "applications.yaml")
    parser.add_argument("--aliases", type=Path, default=REPO / "data" / "aliases.yaml")
    parser.add_argument("--no-commit", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--from-file",
        dest="from_file",
        type=Path,
        default=None,
        help="read every field from a YAML mapping instead of from flags",
    )
    args = parser.parse_args(argv)

    _FILE_FIELDS = (
        "company", "role", "status", "date_applied", "location", "language",
        "job_link", "channel", "source", "docs", "response", "notes",
        "score", "seen",
    )
    if args.from_file:
        # Every one of these is carried by the file. Accepting them here and
        # dropping them silently is how a user believes a value was recorded
        # when it was not.
        # A dest is not a flag: `date_applied` is `--date` and `docs` is
        # `--doc`. Deriving the name from the dest sent the user to delete a
        # flag that does not exist.
        flags = {"date_applied": "--date", "docs": "--doc"}
        supplied = [
            flags.get(name, f"--{name.replace('_', '-')}")
            for name in _FILE_FIELDS
            if getattr(args, name) not in (None, "", [], "pending")
        ]
        if supplied:
            parser.error(
                "--from-file carries every field; remove " + ", ".join(supplied)
            )
    elif not (args.company and args.role and args.status):
        parser.error("--company, --role and --status are required without --from-file")

    if args.seen_again and not args.from_file and args.status != "lead":
        parser.error("--seen-again updates lead rows only")

    try:
        # Inside the try on purpose: opening the path can raise for a
        # directory, an unreadable file, or a filesystem without flock, and
        # outside this handler that escapes to exit 1 -- which this CLI
        # defines as "already recorded". Held for the rest of the process:
        # the read-modify-write below, and the commit after it, must not
        # interleave with another record.py.
        _lock = _hold_exclusively(args.applications)  # noqa: F841
        existing = load(args.applications)
        aliases = load_aliases(args.aliases)
        fields = _read_fields(args.from_file) if args.from_file else {
            "company": args.company,
            "role": args.role,
            "status": args.status,
            "date_applied": args.date_applied,
            "location": args.location,
            "language": args.language,
            "job_link": args.job_link,
            "channel": args.channel,
            "source": args.source,
            "docs": list(args.docs),
            "response": args.response,
            "notes": args.notes,
            "score": args.score,
            "seen": args.seen,
        }
        raw_applied = fields.get("date_applied")
        applied = (
            raw_applied if isinstance(raw_applied, date)
            else date.fromisoformat(raw_applied) if raw_applied else None
        )
        raw_seen = fields.get("seen")
        seen = (
            raw_seen if isinstance(raw_seen, date)
            else date.fromisoformat(raw_seen) if raw_seen else date.today()
        )
        status = str(fields["status"])
        entry = Application(
            company=str(fields["company"]),
            role=str(fields["role"]),
            status=status,
            date_applied=applied,
            location=str(fields.get("location") or ""),
            language=str(fields.get("language") or ""),
            job_link=str(fields.get("job_link") or ""),
            channel=str(fields.get("channel") or ""),
            source=str(fields.get("source") or ""),
            docs=[str(d) for d in (fields.get("docs") or [])],
            response=str(fields.get("response") or "pending"),
            notes=str(fields.get("notes") or ""),
            score=None if fields.get("score") is None else int(fields["score"]),
            # A lead is dated by when it was seen, not by an application that
            # has not happened. Both dates start equal; only the second moves.
            date_seen=seen if status == "lead" else None,
            date_last_seen=seen if status == "lead" else None,
        )
        if args.seen_again and entry.status != "lead":
            raise ValueError("--seen-again updates lead rows only")
    except FileNotFoundError as exc:
        print(f"error: file not found: {exc.filename}", file=sys.stderr)
        return 2
    except (ValueError, yaml.YAMLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        # See dedup.py: without this the exception escapes to exit 1, which
        # this CLI defines as "already applied".
        print(f"error: cannot read inputs: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    company_key = canonical_company(entry.company, aliases)
    role_key = normalize_role(entry.role)

    if args.seen_again:
        for i, app in enumerate(existing):
            if (
                canonical_company(app.company, aliases) != company_key
                or normalize_role(app.role) != role_key
            ):
                continue
            if app.status != "lead":
                print(
                    f"error: '{app.company} — {app.role}' has status "
                    f"{app.status!r}; --seen-again updates lead rows only",
                    file=sys.stderr,
                )
                return 2
            # Deliberately narrow: only the two fields a re-sighting is
            # evidence about. This is not a general update mechanism.
            new_score = fields.get("score") if args.from_file else args.score
            existing[i] = replace(
                app,
                date_last_seen=seen,
                score=app.score if new_score is None else int(new_score),
            )
            try:
                save(args.applications, existing)
            except OSError as exc:
                print(f"error: cannot write {args.applications}: {exc}", file=sys.stderr)
                return 2
            print(f"seen again: {app.company} — {app.role} [{seen.isoformat()}]")
            return _commit(args, f"track: {_one_line(app.company)} — {_one_line(app.role)} [lead seen again]")
        print(
            f"error: no lead row for '{entry.company} — {entry.role}' to update",
            file=sys.stderr,
        )
        return 2

    matches = [
        app
        for app in existing
        if canonical_company(app.company, aliases) == company_key
        and normalize_role(app.role) == role_key
    ]
    # A lead is a vacancy you rated and never applied to. Applying to it, or
    # skipping it, is the documented way it leaves the backlog -- not a second
    # application. So a lead row does not block an append; a decided row does.
    # A second LEAD for the same vacancy is still a duplicate: --seen-again is
    # the way to re-date one.
    blocking = matches if entry.status == "lead" else [
        app for app in matches if app.status != "lead"
    ]
    if blocking and not args.force:
        # Name a decided row over a lead when both match: "you already applied"
        # is the actionable reason, and a lead alone would misreport it.
        app = next((a for a in blocking if a.status != "lead"), blocking[0])
        advice = (
            "Use --seen-again to re-date the one you have."
            if app.status == "lead"
            else "Use --force to add anyway."
        )
        print(
            f"error: already recorded as '{app.company} — {app.role}' "
            f"(status: {app.status}). {advice}",
            file=sys.stderr,
        )
        return 1

    existing.append(entry)
    try:
        save(args.applications, existing)
    except OSError as exc:
        print(f"error: cannot write {args.applications}: {exc}", file=sys.stderr)
        return 2

    print(f"recorded: {entry.company} — {entry.role} [{entry.status}]")
    return _commit(args, f"track: {_one_line(entry.company)} — {_one_line(entry.role)} [{entry.status}]")


def _commit(args, message: str) -> int:
    if args.no_commit:
        return 0
    applications_path = args.applications.resolve()
    repo_root = applications_path.parent
    try:
        add = _git(["add", str(applications_path)], repo_root)
    except FileNotFoundError:
        print(
            "error: entry was written to "
            f"{applications_path} but not committed: git is not installed",
            file=sys.stderr,
        )
        return 2
    if add.returncode != 0:
        print(
            "error: entry was written to "
            f"{applications_path} but not committed: git add failed: "
            f"{add.stderr.strip()}",
            file=sys.stderr,
        )
        return 2
    # The pathspec is load-bearing: without it `git commit` also commits
    # anything else already staged, so an entry could arrive carrying
    # unrelated work -- one entry per commit is the point of the audit trail.
    commit = _git(["commit", "-m", message, "--", str(applications_path)], repo_root)
    if commit.returncode != 0:
        print(
            "error: entry was written to "
            f"{applications_path} but not committed: git commit failed: "
            f"{commit.stderr.strip()}",
            file=sys.stderr,
        )
        return 2
    print(f"committed: {message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
