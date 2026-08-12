import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "dedup.py"


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=REPO,
    )


def _write(p: Path, text: str) -> Path:
    p.write_text(text, encoding="utf-8")
    return p


def test_exit_zero_and_json_when_something_is_new(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07", "--json"]
    )
    assert r.returncode == 0, r.stderr
    payload = json.loads(r.stdout)
    assert payload["counts"] == {"new": 1, "duplicate": 0, "recent_rejection": 0, "in_backlog": 0}
    assert payload["verdicts"][0]["outcome"] == "new"


def test_exit_one_when_everything_is_a_duplicate(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fabrikam\n"
        "    role: Junior AI Security Engineer\n"
        "    status: applied\n"
        "    date_applied: 2026-07-30\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups:\n  - [Fabrikam, Northwind]\n")
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Northwind\n    role: Junior AI Security Engineer\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07", "--json"]
    )
    assert r.returncode == 1
    payload = json.loads(r.stdout)
    assert payload["counts"]["duplicate"] == 1


def test_missing_scan_file_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    r = _run(["--scan", str(tmp_path / "absent.yaml"), "--applications", str(apps)])
    assert r.returncode == 2
    assert "error: file not found:" in r.stderr


def test_scan_file_top_level_list_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(tmp_path / "scan.yaml", "- company: Fresh AG\n  role: SOC Analyst\n")
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 2, r.stdout


def test_scan_file_missing_vacancies_key_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(tmp_path / "scan.yaml", "not_vacancies: []\n")
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 2, r.stdout


def test_scan_file_malformed_yaml_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(tmp_path / "scan.yaml", "vacancies: [unclosed\n")
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 2, r.stdout


def test_scan_file_vacancies_not_a_list_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(tmp_path / "scan.yaml", "vacancies: not a list\n")
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 2, r.stdout


def test_human_output_lists_every_verdict(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n"
        "  - company: Fresh AG\n    role: SOC Analyst\n"
        "  - company: Fresh GmbH\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 0
    assert "NEW" in r.stdout
    assert "DUPLICATE" in r.stdout


def test_json_scan_file_is_accepted(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(
        tmp_path / "scan.json",
        json.dumps({"vacancies": [{"company": "Fresh AG", "role": "SOC Analyst"}]}),
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07", "--json"]
    )
    assert r.returncode == 0


def test_scan_file_vacancies_list_of_scalars_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(tmp_path / "scan.yaml", "vacancies:\n  - 1\n  - 2\n")
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 2


def test_scan_file_vacancies_list_with_null_element_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(tmp_path / "scan.yaml", "vacancies:\n  - null\n")
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 2


def test_scan_file_empty_vacancies_list_exits_one(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    scan = _write(tmp_path / "scan.yaml", "vacancies: []\n")
    r = _run(
        ["--scan", str(scan), "--applications", str(apps),
         "--aliases", str(aliases), "--today", "2026-08-07"]
    )
    assert r.returncode == 1


def test_structurally_wrong_applications_file_exits_two(tmp_path: Path):
    """Valid YAML of the wrong shape must not land on 1 = "nothing new"."""
    scan = _write(tmp_path / "scan.yaml", "vacancies:\n  - company: Foo\n    role: Bar\n")
    apps = _write(tmp_path / "apps.yaml", "- company: Foo\n  role: Bar\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases)])
    assert r.returncode == 2, r.stdout + r.stderr
    assert "error:" in r.stderr


def test_null_entry_in_applications_exits_two(tmp_path: Path):
    scan = _write(tmp_path / "scan.yaml", "vacancies:\n  - company: Foo\n    role: Bar\n")
    apps = _write(tmp_path / "apps.yaml", "applications:\n  - null\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    r = _run(["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases)])
    assert r.returncode == 2, r.stdout + r.stderr


def test_structurally_wrong_aliases_file_exits_two(tmp_path: Path):
    scan = _write(tmp_path / "scan.yaml", "vacancies:\n  - company: Foo\n    role: Bar\n")
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "- [A, B]\n")
    r = _run(["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases)])
    assert r.returncode == 2, r.stdout + r.stderr


def test_alias_group_written_as_a_bare_string_exits_two(tmp_path: Path):
    """`- Fabrikam` instead of `- [Fabrikam, Northwind]` used to be iterated
    per character, producing a silent per-letter alias map."""
    scan = _write(tmp_path / "scan.yaml", "vacancies:\n  - company: Foo\n    role: Bar\n")
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups:\n  - Fabrikam\n")
    r = _run(["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases)])
    assert r.returncode == 2, r.stdout + r.stderr
    assert "group" in r.stderr.lower()


LEAD_APPS = (
    "applications:\n"
    "  - company: Fresh AG\n"
    "    role: SOC Analyst\n"
    "    status: lead\n"
    "    score: 82\n"
    "    date_seen: 2026-08-02\n"
    "    date_last_seen: 2026-08-10\n"
)
RULES = "rating:\n  green_min: 70\n  yellow_min: 40\n"


def test_a_backlog_row_is_reported_and_exits_zero(tmp_path: Path):
    """Backlog-only must not land on 1 = "nothing new": the skill stops there,
    and the backlog would be invisible again."""
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases),
         "--rules", str(rules), "--today", "2026-08-11", "--json"]
    )
    assert r.returncode == 0, r.stderr
    payload = json.loads(r.stdout)
    assert payload["counts"]["in_backlog"] == 1
    assert payload["counts"]["new"] == 0
    assert payload["verdicts"][0]["outcome"] == "in_backlog"


def test_only_duplicates_still_exit_one(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n  - company: Fresh AG\n    role: SOC Analyst\n    status: applied\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(
        ["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases),
         "--rules", str(rules), "--today", "2026-08-11"]
    )
    assert r.returncode == 1


def test_backlog_flag_lists_rows_without_a_scan(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    rules = _write(tmp_path / "rules.yaml", RULES)
    r = _run(["--backlog", "--applications", str(apps), "--rules", str(rules),
              "--today", "2026-08-11"])
    assert r.returncode == 0, r.stderr
    assert "Fresh AG" in r.stdout
    assert "green" in r.stdout
    assert "9 days" in r.stdout


def test_backlog_flag_on_an_empty_backlog_exits_one(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    r = _run(["--backlog", "--applications", str(apps), "--rules", str(rules),
              "--today", "2026-08-11"])
    assert r.returncode == 1


def test_neither_scan_nor_backlog_is_a_usage_error(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    r = _run(["--applications", str(apps)])
    assert r.returncode == 2
    assert "--scan" in r.stderr


def test_a_rules_file_without_thresholds_exits_two(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    rules = _write(tmp_path / "rules.yaml", "rating:\n  hard_blocker_forces: red\n")
    r = _run(["--backlog", "--applications", str(apps), "--rules", str(rules),
              "--today", "2026-08-11"])
    assert r.returncode == 2
    assert "error:" in r.stderr


def test_backlog_flag_omits_a_vacancy_already_applied_to(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: 82\n"
        "    date_seen: 2026-08-02\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: applied\n"
        "    date_applied: 2026-08-11\n",
    )
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    r = _run(["--backlog", "--applications", str(apps), "--aliases", str(aliases),
              "--rules", str(rules), "--today", "2026-08-11"])
    assert r.returncode == 1, r.stdout
    assert "Fresh AG" not in r.stdout


def test_scan_and_backlog_together_is_a_usage_error(tmp_path: Path):
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    rules = _write(tmp_path / "rules.yaml", RULES)
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(["--scan", str(scan), "--backlog", "--applications", str(apps),
              "--aliases", str(aliases), "--rules", str(rules), "--today", "2026-08-11"])
    assert r.returncode == 2
    assert "one at a time" in r.stderr


def test_backlog_with_json_is_a_usage_error(tmp_path: Path):
    """Asking for JSON and getting human text at exit 0 is worse than an error."""
    apps = _write(tmp_path / "apps.yaml", LEAD_APPS)
    rules = _write(tmp_path / "rules.yaml", RULES)
    r = _run(["--backlog", "--json", "--applications", str(apps),
              "--rules", str(rules), "--today", "2026-08-11"])
    assert r.returncode == 2
    assert "JSON" in r.stderr or "json" in r.stderr


def test_a_scan_only_run_does_not_need_thresholds(tmp_path: Path):
    """green_min/yellow_min band the backlog view. A scan does not use them,
    so a rules file without them must not fail the scan."""
    apps = _write(tmp_path / "apps.yaml", "applications: []\n")
    aliases = _write(tmp_path / "aliases.yaml", "groups: []\n")
    rules = _write(tmp_path / "rules.yaml", "rating:\n  hard_blocker_forces: red\n")
    scan = _write(
        tmp_path / "scan.yaml",
        "vacancies:\n  - company: Fresh AG\n    role: SOC Analyst\n",
    )
    r = _run(["--scan", str(scan), "--applications", str(apps), "--aliases", str(aliases),
              "--rules", str(rules), "--today", "2026-08-11"])
    assert r.returncode == 0, r.stderr


def test_a_lead_without_a_score_does_not_print_python_none(tmp_path: Path):
    apps = _write(
        tmp_path / "apps.yaml",
        "applications:\n  - company: Fresh AG\n    role: SOC Analyst\n"
        "    status: lead\n    date_seen: 2026-08-01\n",
    )
    rules = _write(tmp_path / "rules.yaml", RULES)
    r = _run(["--backlog", "--applications", str(apps), "--rules", str(rules),
              "--today", "2026-08-11"])
    assert r.returncode == 0, r.stderr
    assert "None" not in r.stdout
    assert "no score" in r.stdout
