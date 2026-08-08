import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "record.py"


def _run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd or REPO),
    )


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
