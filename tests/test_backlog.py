from datetime import date

import pytest

from jobsearch.backlog import (
    DEFAULT_STALE_DAYS,
    band,
    load_thresholds,
    rows,
)
from jobsearch.models import Application

TODAY = date(2026, 8, 11)


def _lead(company, role, score=None, seen=None, last_seen=None):
    return Application(
        company=company,
        role=role,
        status="lead",
        score=score,
        date_seen=seen,
        date_last_seen=last_seen,
    )


def test_only_lead_rows_are_selected():
    apps = [
        _lead("Fresh AG", "SOC Analyst", score=80, seen=date(2026, 8, 1)),
        Application(company="Adatum", role="IT Sec", status="applied"),
        Application(company="Litware", role="SOC", status="skipped"),
    ]
    assert [r.app.company for r in rows(apps, TODAY, 70, 40)] == ["Fresh AG"]


def test_band_follows_the_thresholds_it_is_given():
    assert band(82, 70, 40) == "green"
    assert band(55, 70, 40) == "yellow"
    assert band(12, 70, 40) == "below"
    assert band(None, 70, 40) == "unrated"
    # The same score re-bands when the thresholds move; nothing is stored.
    assert band(82, 90, 40) == "yellow"


def test_highest_score_first_then_longest_waiting():
    apps = [
        _lead("Low", "R", score=50, seen=date(2026, 8, 10)),
        _lead("HighNew", "R", score=90, seen=date(2026, 8, 10)),
        _lead("HighOld", "R", score=90, seen=date(2026, 8, 1)),
    ]
    assert [r.app.company for r in rows(apps, TODAY, 70, 40)] == [
        "HighOld",
        "HighNew",
        "Low",
    ]


def test_days_waiting_counts_from_first_sighting():
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 8, 2), last_seen=date(2026, 8, 10))]
    assert rows(apps, TODAY, 70, 40)[0].days_waiting == 9


def test_staleness_counts_from_the_last_sighting_not_the_first():
    """An old debt against a posting advertised yesterday is not stale."""
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 6, 1), last_seen=date(2026, 8, 10))]
    row = rows(apps, TODAY, 70, 40)[0]
    assert row.days_waiting == 71
    assert row.days_since_seen == 1
    assert row.stale is False


def test_a_row_unseen_past_the_threshold_is_stale():
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 6, 1), last_seen=date(2026, 7, 1))]
    assert rows(apps, TODAY, 70, 40)[0].stale is True


def test_the_stale_boundary_is_exclusive():
    exactly = TODAY.toordinal() - DEFAULT_STALE_DAYS
    apps = [_lead("Fresh AG", "R", score=80, last_seen=date.fromordinal(exactly))]
    assert rows(apps, TODAY, 70, 40)[0].stale is False


def test_a_row_never_seen_again_falls_back_to_the_first_sighting():
    apps = [_lead("Fresh AG", "R", score=80, seen=date(2026, 6, 1), last_seen=None)]
    assert rows(apps, TODAY, 70, 40)[0].days_since_seen == 71


def test_a_row_with_no_dates_at_all_is_not_stale_and_does_not_crash():
    apps = [_lead("Fresh AG", "R", score=80)]
    row = rows(apps, TODAY, 70, 40)[0]
    assert row.days_waiting is None
    assert row.days_since_seen is None
    assert row.stale is False


def test_thresholds_are_read_from_the_rules_file(tmp_path):
    p = tmp_path / "skip_rules.yaml"
    p.write_text("rating:\n  green_min: 70\n  yellow_min: 40\n", encoding="utf-8")
    assert load_thresholds(p) == (70, 40)


def test_a_rules_file_without_thresholds_is_an_error_not_a_default(tmp_path):
    p = tmp_path / "skip_rules.yaml"
    p.write_text("rating:\n  hard_blocker_forces: red\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_thresholds(p)


def test_a_rules_file_that_is_not_a_mapping_is_an_error(tmp_path):
    p = tmp_path / "skip_rules.yaml"
    p.write_text("- green_min\n- yellow_min\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_thresholds(p)


def test_a_rating_key_written_as_a_list_is_an_error_not_a_type_error(tmp_path):
    """A list contains the string 'green_min', so an `in` test passes and the
    failure surfaces as a TypeError from indexing instead of a named error."""
    p = tmp_path / "skip_rules.yaml"
    p.write_text("rating:\n  - green_min\n  - yellow_min\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_thresholds(p)


def test_a_rules_file_holding_a_bare_scalar_is_an_error(tmp_path):
    p = tmp_path / "skip_rules.yaml"
    p.write_text("just a string\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_thresholds(p)


def test_a_lead_that_was_applied_to_leaves_the_backlog():
    apps = [
        _lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
        Application(company="Fresh AG", role="SOC Analyst", status="applied",
                    date_applied=date(2026, 8, 11)),
    ]
    assert rows(apps, TODAY, 70, 40) == []


def test_a_lead_that_was_skipped_leaves_the_backlog():
    apps = [
        _lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
        Application(company="Fresh AG", role="SOC Analyst", status="skipped"),
    ]
    assert rows(apps, TODAY, 70, 40) == []


def test_a_decided_row_supersedes_a_lead_across_the_gender_marker():
    """The lead was captured from one channel and applied to from another,
    where the title carried '(m/w/d)'. Same vacancy, so the lead is gone."""
    apps = [
        _lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
        Application(company="Fresh AG", role="SOC Analyst (m/w/d)", status="applied",
                    date_applied=date(2026, 8, 11)),
    ]
    assert rows(apps, TODAY, 70, 40) == []


def test_a_decided_row_supersedes_a_lead_across_an_alias_group():
    apps = [
        _lead("Fabrikam", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
        Application(company="Northwind", role="SOC Analyst", status="applied",
                    date_applied=date(2026, 8, 11)),
    ]
    aliases = {"fabrikam": "fabrikam", "northwind": "fabrikam"}
    assert rows(apps, TODAY, 70, 40, aliases=aliases) == []
    # Without the alias map the two names are different employers, so the
    # lead legitimately survives -- this asserts the alias map is doing the work.
    assert len(rows(apps, TODAY, 70, 40)) == 1


def test_a_different_role_at_a_company_you_applied_to_stays_in_the_backlog():
    apps = [
        _lead("Fresh AG", "Cloud Security Engineer", score=75, seen=date(2026, 8, 2)),
        Application(company="Fresh AG", role="SOC Analyst", status="applied",
                    date_applied=date(2026, 8, 11)),
    ]
    assert [r.app.role for r in rows(apps, TODAY, 70, 40)] == ["Cloud Security Engineer"]
