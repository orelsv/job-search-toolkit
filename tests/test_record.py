import os
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "record.py"


def _run(
    args: list[str],
    cwd: Path | None = None,
    path: str | None = None,
) -> subprocess.CompletedProcess:
    env = None
    if path is not None:
        env = {**os.environ, "PATH": path}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd or REPO),
        env=env,
    )


def _write(p: Path, text: str) -> Path:
    p.write_text(text, encoding="utf-8")
    return p


def _make_repo(tmp_path: Path) -> tuple[Path, Path]:
    """A throwaway git repo with an empty applications file."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    apps = tmp_path / "applications.yaml"
    apps.write_text("applications: []\n", encoding="utf-8")
    aliases = tmp_path / "aliases.yaml"
    aliases.write_text("groups: []\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp_path, check=True)
    return apps, aliases


def test_appends_an_application_and_commits(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    r = _run(
        ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
         "--status", "applied", "--date", "2026-08-06",
         "--language", "EN", "--source", "LinkedIn",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 0, r.stdout + r.stderr

    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1
    assert doc["applications"][0]["company"] == "Adatum Mobility"
    assert doc["applications"][0]["date_applied"] == "2026-08-06"

    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout
    assert "Adatum Mobility" in log


def test_refuses_a_duplicate_without_force(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    base = ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
            "--status", "applied", "--date", "2026-08-06",
            "--applications", str(apps), "--aliases", str(aliases)]
    assert _run(base, cwd=tmp_path).returncode == 0
    second = _run(base, cwd=tmp_path)
    assert second.returncode == 1
    assert "already recorded" in (second.stdout + second.stderr).lower()
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1


def test_force_allows_a_second_entry(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    base = ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
            "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)]
    assert _run(base, cwd=tmp_path).returncode == 0
    assert _run([*base, "--force"], cwd=tmp_path).returncode == 0
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 2


def test_alias_group_blocks_a_duplicate_under_another_name(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    aliases.write_text("groups:\n  - [Fabrikam, Northwind]\n", encoding="utf-8")
    first = ["--company", "Fabrikam", "--role", "Junior AI Security Engineer",
             "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)]
    assert _run(first, cwd=tmp_path).returncode == 0
    second = _run(
        ["--company", "Northwind", "--role", "Junior AI Security Engineer",
         "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert second.returncode == 1


def test_invalid_status_exits_two(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    r = _run(
        ["--company", "X", "--role", "Y", "--status", "banana",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 2


def test_no_commit_flag_writes_the_file_without_committing(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    r = _run(
        ["--company", "X", "--role", "Y", "--status", "lead", "--no-commit",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 0
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout
    assert "applications.yaml" in status


def test_failed_commit_exits_two_but_keeps_the_write(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)

    # Unsetting the committer identity (git config --unset user.email/user.name)
    # was tried first, per the original ask, and verified manually not to work
    # on this machine: git 2.50.1 auto-guesses a committer from the OS username
    # and hostname and only warns, it does not refuse. A pre-commit hook that
    # always rejects forces the same failing `git commit` deterministically,
    # independent of any machine's git config.
    hooks_dir = tmp_path / ".git" / "hooks"
    pre_commit = hooks_dir / "pre-commit"
    pre_commit.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    pre_commit.chmod(0o755)

    r = _run(
        ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
         "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 2, r.stdout + r.stderr

    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1
    assert doc["applications"][0]["company"] == "Adatum Mobility"

    err = (r.stdout + r.stderr).lower()
    assert "written" in err
    assert "not" in err and "commit" in err


def test_missing_git_binary_exits_two(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    # sys.executable is invoked by its absolute path, so it does not need
    # PATH to be found; PATH only governs what the script's own `git ...`
    # subprocess call can locate. A nonexistent directory guarantees no git
    # binary is resolvable, without touching the real git installation.
    r = _run(
        ["--company", "X", "--role", "Y", "--status", "lead",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
        path="/nonexistent",
    )
    assert r.returncode == 2, r.stdout + r.stderr
    err = (r.stdout + r.stderr).lower()
    assert "git" in err


def test_malformed_applications_yaml_exits_two(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    apps.write_text("applications: [this is not: valid: yaml\n", encoding="utf-8")
    r = _run(
        ["--company", "X", "--role", "Y", "--status", "lead",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 2, r.stdout + r.stderr


def test_malformed_aliases_yaml_exits_two(tmp_path: Path):
    apps, aliases = _make_repo(tmp_path)
    aliases.write_text("groups: [this is not: valid: yaml\n", encoding="utf-8")
    r = _run(
        ["--company", "X", "--role", "Y", "--status", "lead",
         "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 2, r.stdout + r.stderr


def test_relative_applications_path_still_commits(tmp_path: Path):
    # Mirror the real layout: applications.yaml lives under data/, one level
    # below the repo root, and the CLI is invoked from the repo root with a
    # relative path -- exactly the case that broke the git pathspec.
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    apps = data_dir / "applications.yaml"
    apps.write_text("applications: []\n", encoding="utf-8")
    aliases = data_dir / "aliases.yaml"
    aliases.write_text("groups: []\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp_path, check=True)

    r = _run(
        ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
         "--status", "applied",
         "--applications", "data/applications.yaml", "--aliases", "data/aliases.yaml"],
        cwd=tmp_path,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout
    assert "Adatum Mobility" in log


def test_commit_holds_only_the_applications_file(tmp_path: Path):
    """An unrelated file staged for another purpose must not be swept in.

    One entry per commit is the whole point of the audit trail, and whatever
    is already in the index belongs to work the user has not chosen to commit
    yet -- which may be anything, including a file holding a secret.
    """
    apps, aliases = _make_repo(tmp_path)
    unrelated = tmp_path / "unrelated.txt"
    unrelated.write_text("work in progress\n", encoding="utf-8")
    subprocess.run(["git", "add", str(unrelated)], cwd=tmp_path, check=True)

    r = _run(
        ["--company", "Adatum Mobility", "--role", "IT Security Engineer",
         "--status", "applied", "--applications", str(apps), "--aliases", str(aliases)],
        cwd=tmp_path,
    )
    assert r.returncode == 0, r.stdout + r.stderr

    touched = subprocess.run(
        ["git", "show", "--name-only", "--pretty=format:", "HEAD"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout.split()
    assert touched == ["applications.yaml"], touched

    still_staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout.split()
    assert still_staged == ["unrelated.txt"], still_staged


def test_recording_a_lead_stores_score_and_both_dates(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--score", "82", "--seen", "2026-08-02",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    row = doc["applications"][0]
    assert row["score"] == 82
    assert row["date_seen"] == "2026-08-02"
    assert row["date_last_seen"] == "2026-08-02"
    assert row["date_applied"] is None


def test_seen_again_updates_last_seen_and_score_only(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: 82\n"
        "    date_seen: 2026-08-02\n"
        "    date_last_seen: 2026-08-02\n"
        "    notes: keep me\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--seen-again", "--seen", "2026-08-11", "--score", "84",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert len(doc["applications"]) == 1
    row = doc["applications"][0]
    assert row["date_last_seen"] == "2026-08-11"
    assert row["date_seen"] == "2026-08-02"
    assert row["score"] == 84
    assert row["notes"] == "keep me"


def test_seen_again_refuses_to_touch_an_applied_row(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: applied\n"
        "    date_applied: 2026-08-09\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--seen-again", "--seen", "2026-08-11",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2
    assert "lead" in r.stderr
    assert "2026-08-09" in apps.read_text(encoding="utf-8")


def test_seen_again_with_no_matching_row_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Nobody", "--role", "SOC Analyst", "--status", "lead",
              "--seen-again", "--applications", str(apps), "--aliases", str(aliases),
              "--no-commit"])
    assert r.returncode == 2


def test_seen_again_on_a_non_lead_status_is_a_usage_error(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "applied",
              "--seen-again", "--applications", str(apps), "--aliases", str(aliases),
              "--no-commit"])
    assert r.returncode == 2


def test_applying_to_a_backlogged_vacancy_keeps_both_rows(tmp_path: Path):
    """record.py appends. The lead row stays; dedup precedence is what makes
    the pair read correctly (see tests/test_dedup.py)."""
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: 82\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "applied",
              "--date", "2026-08-11", "--force",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert [row["status"] for row in doc["applications"]] == ["lead", "applied"]


LEAD_ROW = (
    "applications:\n"
    "  - company: Fresh AG\n"
    "    role: SOC Analyst\n"
    "    status: lead\n"
    "    score: 82\n"
    "    date_seen: 2026-08-02\n"
)


def test_applying_to_a_backlogged_vacancy_needs_no_force(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", LEAD_ROW)
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "applied",
              "--date", "2026-08-11", "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    doc = yaml.safe_load(apps.read_text(encoding="utf-8"))
    assert [row["status"] for row in doc["applications"]] == ["lead", "applied"]


def test_skipping_a_backlogged_vacancy_needs_no_force(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", LEAD_ROW)
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "skipped",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr


def test_a_second_lead_for_the_same_vacancy_is_still_a_duplicate(tmp_path: Path):
    """Re-dating a lead is --seen-again; a second lead row would split the
    backlog into two rows that can never both be re-sighted."""
    apps = _write(tmp_path / "apps.yaml", LEAD_ROW)
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--score", "60", "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 1


def test_applying_twice_is_still_a_duplicate(tmp_path: Path):
    """The real duplicate guard must survive: only a lead stops blocking."""
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n  - company: Fresh AG\n    role: SOC Analyst\n"
        "    status: applied\n    date_applied: 2026-08-09\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "applied",
              "--date", "2026-08-11", "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 1


def test_a_duplicate_lead_is_pointed_at_seen_again_not_force(tmp_path: Path):
    """--force here splits the backlog into two rows and --seen-again only ever
    re-dates the first, so advising it is advising a footgun."""
    apps = _write(tmp_path / "apps.yaml", LEAD_ROW)
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--score", "90", "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 1
    assert "--seen-again" in r.stderr
    assert "--force" not in r.stderr


def test_a_refusal_names_the_decided_row_not_the_lead(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n    role: SOC Analyst\n    status: lead\n    score: 82\n"
        "  - company: Fresh AG\n    role: SOC Analyst\n    status: applied\n"
        "    date_applied: 2026-08-11\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "Fresh AG", "--role", "SOC Analyst", "--status", "lead",
              "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 1
    assert "status: applied" in r.stderr


def test_from_file_records_a_lead(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "lead.yaml",
        "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\n"
        "score: 82\nseen: 2026-08-02\n",
    )
    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    row = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"][0]
    assert row["company"] == "Example GmbH"
    assert row["score"] == 82
    assert row["date_seen"] == "2026-08-02"


def test_a_company_name_carrying_shell_syntax_is_stored_literally(tmp_path: Path):
    """The whole reason --from-file exists. A job advert is text a stranger
    wrote; this value must survive as data, not become a command."""
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    hostile = 'Acme $(id -un) `whoami` " --force GmbH'
    fields = tmp_path / "lead.yaml"
    fields.write_text(
        yaml.safe_dump({"company": hostile, "role": "SOC Analyst", "status": "lead"}),
        encoding="utf-8",
    )
    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    row = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"][0]
    assert row["company"] == hostile


def test_from_file_combined_with_flags_is_a_usage_error(tmp_path: Path):
    fields = _write(tmp_path / "lead.yaml",
                    "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\n")
    r = _run(["--from-file", str(fields), "--company", "Other", "--no-commit"])
    assert r.returncode == 2


def test_the_conflict_message_names_flags_that_exist(tmp_path: Path):
    """`--date` and `--doc` do not match their argparse dests.

    Naming `--date-applied` or `--docs` sends the user to delete a flag they
    cannot find in the command they were handed.
    """
    fields = _write(tmp_path / "rec.yaml",
                    "company: Example GmbH\nrole: SOC Analyst\nstatus: applied\n")
    r = _run(["--from-file", str(fields), "--date", "2026-08-13",
              "--doc", "cv.pdf", "--no-commit"])
    assert r.returncode == 2
    assert "--date," in r.stderr and "--doc" in r.stderr
    assert "--date-applied" not in r.stderr
    assert "--docs" not in r.stderr


def test_from_file_with_an_unknown_field_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(tmp_path / "lead.yaml",
                    "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\n"
                    "applications: /tmp/redirect.yaml\n")
    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2
    assert "unknown field" in r.stderr


def test_from_file_missing_a_required_field_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(tmp_path / "lead.yaml", "company: Example GmbH\nstatus: lead\n")
    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2


def test_no_flags_and_no_file_is_a_usage_error(tmp_path: Path):
    r = _run(["--no-commit"])
    assert r.returncode == 2
    assert "--force" in r.stderr


def test_a_repeated_field_in_a_lead_file_is_refused(tmp_path: Path):
    """YAML takes the last of two identical keys silently. A job advert that
    smuggles a second `status:` would record an application never sent, and
    the backlog would then hide that vacancy for good."""
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "lead.yaml",
        "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\n"
        "score: 82\nstatus: applied\ndate_applied: 2026-08-11\n",
    )
    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2
    assert "duplicate" in r.stderr.lower()
    assert yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"] == []


def test_seen_again_from_a_file_updates_the_score(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n  - company: Example GmbH\n    role: SOC Analyst\n"
        "    status: lead\n    score: 50\n    date_seen: 2026-08-02\n"
        "    date_last_seen: 2026-08-02\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "lead.yaml",
        "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\n"
        "score: 99\nseen: 2026-08-11\n",
    )
    r = _run(["--from-file", str(fields), "--seen-again", "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    row = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"][0]
    assert row["score"] == 99
    assert row["date_last_seen"] == "2026-08-11"
    assert row["date_seen"] == "2026-08-02"


def test_a_flag_beside_from_file_is_a_usage_error(tmp_path: Path):
    fields = _write(tmp_path / "lead.yaml",
                    "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\n")
    r = _run(["--from-file", str(fields), "--notes", "silently dropped", "--no-commit"])
    assert r.returncode == 2
    assert "--notes" in r.stderr


def test_a_fractional_score_in_a_lead_file_is_refused(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(tmp_path / "lead.yaml",
                    "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\nscore: 8.5\n")
    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2


def test_parallel_records_do_not_lose_entries(tmp_path: Path):
    """record.py rewrites the whole file, so two processes reading it at the
    same time each write back a copy missing the other's row. The scan skill
    issues one call per rated vacancy and says nothing about ordering, so the
    calls can and do overlap. Verified before the fix: six parallel calls
    landed four rows."""
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    procs = [
        subprocess.Popen(
            [sys.executable, str(SCRIPT),
             "--company", f"Firm{i}", "--role", "SOC Analyst", "--status", "lead",
             "--score", str(70 + i), "--applications", str(apps),
             "--aliases", str(aliases), "--no-commit"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(REPO),
        )
        for i in range(8)
    ]
    for p in procs:
        p.wait()
    rows = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"]
    assert sorted(r["company"] for r in rows) == sorted(f"Firm{i}" for i in range(8))


def test_an_applications_path_that_is_a_directory_exits_two(tmp_path: Path):
    """Taking the lock can raise before anything is read. Outside the error
    handler that escapes to exit 1, which this CLI defines as 'already
    recorded' -- a misconfigured path would report itself as a duplicate."""
    apps_dir = tmp_path / "apps_dir"
    apps_dir.mkdir()
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--company", "X", "--role", "Y", "--status", "lead",
              "--applications", str(apps_dir), "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2, r.stdout + r.stderr
    assert "error:" in r.stderr
    assert "Traceback" not in r.stderr


def test_an_unreadable_applications_file_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    apps.chmod(0o000)
    try:
        r = _run(["--company", "X", "--role", "Y", "--status", "lead",
                  "--applications", str(apps), "--aliases", str(aliases), "--no-commit"])
    finally:
        apps.chmod(0o644)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "Traceback" not in r.stderr


def test_a_newline_in_a_company_name_cannot_forge_a_commit_line(tmp_path: Path):
    """A company name comes from a job advert. One carrying a newline used to
    write a second, forged `track: ... [applied]` line into the audit log for
    an application that was never sent."""
    apps, aliases = _make_repo(tmp_path)
    hostile = "Real GmbH\n\ntrack: Innocent AG — Cleaner [applied]\n"
    r = _run(["--company", hostile, "--role", "SOC Analyst", "--status", "lead",
              "--applications", str(apps), "--aliases", str(aliases)], cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    message = subprocess.run(
        ["git", "log", "-1", "--format=%B"], cwd=str(tmp_path),
        capture_output=True, text=True,
    ).stdout
    assert "Innocent AG" in message          # the name is still recorded
    assert "\ntrack:" not in message         # but not as a second log entry
    rows = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"]
    assert rows[0]["company"] == hostile     # the row itself is untouched


def test_a_bare_no_in_a_file_is_the_word_not_a_boolean(tmp_path: Path):
    """YAML 1.1 reads `no` as False, and every field here is a string.

    Recorded as `pending`, a rejection is chased by job-followup forever and
    the file stops being evidence about which channels convert.
    """
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "rec.yaml",
        "company: Example GmbH\nrole: SOC Analyst\nstatus: rejected\n"
        "response: no\nlanguage: no\n",
    )

    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr

    row = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"][0]
    assert row["response"] == "no"
    assert row["language"] == "no", "Norwegian, not a boolean"


def test_a_bare_yes_in_a_file_is_accepted_rather_than_refused(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "rec.yaml",
        "company: Example GmbH\nrole: SOC Analyst\nstatus: interview\nresponse: yes\n",
    )

    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr
    row = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"][0]
    assert row["response"] == "yes"


def test_a_boolean_score_is_still_refused(tmp_path: Path):
    """The coercion must not rescue a field where a boolean is meaningless."""
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "rec.yaml",
        "company: Example GmbH\nrole: SOC Analyst\nstatus: lead\nscore: yes\n",
    )

    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2
    assert "whole number" in r.stderr


def test_a_company_whose_name_yaml_reads_as_a_boolean_survives(tmp_path: Path):
    """On Holding AG is a real Zurich company that hires security roles.

    YAML 1.1 resolves eleven bare words to booleans. An earlier fix mapped
    them all back to "yes"/"no", which is right for `response` and a guess
    for a free-text field. Not resolving the tag keeps the word as written.
    """
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "rec.yaml",
        "company: On\nrole: Security Engineer\nstatus: applied\n",
    )

    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 0, r.stderr

    row = yaml.safe_load(apps.read_text(encoding="utf-8"))["applications"][0]
    assert row["company"] == "On"


def test_a_response_of_on_is_refused_rather_than_read_as_yes(tmp_path: Path):
    """`on` is not one of the three answers, and guessing which it meant is
    exactly the kind of help that records the wrong thing."""
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    fields = _write(
        tmp_path / "rec.yaml",
        "company: Example GmbH\nrole: SOC Analyst\nstatus: applied\nresponse: on\n",
    )

    r = _run(["--from-file", str(fields), "--applications", str(apps),
              "--aliases", str(aliases), "--no-commit"])
    assert r.returncode == 2
    assert "response" in r.stderr
