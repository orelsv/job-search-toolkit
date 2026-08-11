from datetime import date

from jobsearch.dedup import classify, classify_all
from jobsearch.models import Application

TODAY = date(2026, 8, 7)
ALIASES = {"fabrikam": "fabrikam", "northwind": "fabrikam"}


def _app(company, role, status, applied=None):
    return Application(
        company=company, role=role, status=status, date_applied=applied
    )


def _lead(company, role, score=None, seen=None, last_seen=None):
    return Application(
        company=company,
        role=role,
        status="lead",
        score=score,
        date_seen=seen,
        date_last_seen=last_seen,
    )


def test_unseen_company_is_new():
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, [], ALIASES, TODAY)
    assert v.outcome == "new"
    assert v.matched is None


def test_same_company_and_role_is_duplicate():
    existing = [_app("Adatum Mobility", "IT Security Engineer", "applied", date(2026, 8, 6))]
    v = classify(
        {"company": "Adatum Mobility", "role": "IT Security Engineer"},
        existing, ALIASES, TODAY,
    )
    assert v.outcome == "duplicate"
    assert v.matched is existing[0]


def test_legal_suffix_difference_still_duplicate():
    existing = [_app("beispielwerk GmbH", "Cyber Security Analyst", "rejected", date(2026, 6, 24))]
    v = classify(
        {"company": "beispielwerk", "role": "Cyber Security Analyst"},
        existing, ALIASES, TODAY,
    )
    assert v.outcome == "duplicate"
    assert v.matched is existing[0]


def test_alias_group_is_caught_across_names():
    """A recruiter's listing under a second name is the same application.

    This is the case memory alone missed in production; the names here are
    placeholders, not the real firms.
    """
    existing = [_app("Fabrikam", "Junior AI Security Engineer", "applied", date(2026, 7, 30))]
    v = classify(
        {"company": "Northwind", "role": "Junior AI Security Engineer"},
        existing, ALIASES, TODAY,
    )
    assert v.outcome == "duplicate"
    assert v.matched is existing[0]


def test_recent_rejection_reports_the_company():
    existing = [_app("Litware AG", "System Engineer Entra ID", "rejected", date(2026, 6, 6))]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "recent_rejection"
    assert v.matched is existing[0]
    assert "Litware" in v.reason or "litware" in v.reason


def test_rejection_older_than_window_is_new():
    existing = [_app("Litware AG", "System Engineer Entra ID", "rejected", date(2025, 6, 6))]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "new"


def test_rejection_without_a_date_does_not_crash_and_is_new():
    existing = [_app("Litware AG", "System Engineer Entra ID", "rejected", None)]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "new"


def test_reapply_window_is_configurable():
    existing = [_app("Litware AG", "Anything", "rejected", date(2026, 7, 1))]
    v = classify(
        {"company": "Litware AG", "role": "SOC Analyst"},
        existing, ALIASES, TODAY, reapply_days=10,
    )
    assert v.outcome == "new"


def test_duplicate_beats_recent_rejection_when_both_apply():
    existing = [
        _app("Litware AG", "SOC Analyst", "rejected", date(2026, 7, 1)),
    ]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_classify_all_preserves_input_order_and_length():
    existing = [_app("Adatum Mobility", "IT Security Engineer", "applied", date(2026, 8, 6))]
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Adatum Mobility", "role": "IT Security Engineer"},
    ]
    verdicts = classify_all(candidates, existing, ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["new", "duplicate"]


def test_candidates_within_the_same_batch_deduplicate_against_each_other():
    """A vacancy arriving from two channels in one scan must be caught once."""
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Fresh GmbH", "role": "SOC Analyst"},
    ]
    verdicts = classify_all(candidates, [], ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["new", "duplicate"]


def test_rejection_dated_in_the_future_is_new():
    """A rejection dated after today must not fire the re-apply window."""
    existing = [_app("Litware AG", "System Engineer Entra ID", "rejected", date(2026, 12, 1))]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "new"


def test_a_stored_lead_is_in_backlog_not_duplicate():
    existing = [_lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2))]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "in_backlog"
    assert v.matched is existing[0]
    assert "2026-08-02" in v.reason


def test_skipped_reads_as_duplicate():
    existing = [_app("Fresh AG", "SOC Analyst", "skipped")]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_applied_beats_lead_when_the_lead_row_comes_first():
    existing = [
        _lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
        _app("Fresh AG", "SOC Analyst", "applied", date(2026, 8, 9)),
    ]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_applied_beats_lead_when_the_lead_row_comes_last():
    """The same fixture in the opposite order. Two orders, or the assertion
    proves nothing about precedence -- only about this arrangement."""
    existing = [
        _app("Fresh AG", "SOC Analyst", "applied", date(2026, 8, 9)),
        _lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2)),
    ]
    v = classify({"company": "Fresh AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "duplicate"


def test_a_lead_at_a_company_that_rejected_another_role_is_still_in_backlog():
    existing = [
        _app("Litware AG", "System Engineer Entra ID", "rejected", date(2026, 7, 1)),
        _lead("Litware AG", "SOC Analyst", score=71, seen=date(2026, 8, 2)),
    ]
    v = classify({"company": "Litware AG", "role": "SOC Analyst"}, existing, ALIASES, TODAY)
    assert v.outcome == "in_backlog"


def test_second_sighting_in_one_batch_is_a_duplicate_not_a_backlog_row():
    """Two channels, one scan, one vacancy. It has never been in the backlog,
    so it must not be reported as sitting in one."""
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Fresh GmbH", "role": "SOC Analyst"},
    ]
    verdicts = classify_all(candidates, [], ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["new", "duplicate"]
    assert "batch" in verdicts[1].reason


def test_a_backlogged_vacancy_arriving_twice_reports_backlog_then_batch():
    existing = [_lead("Fresh AG", "SOC Analyst", score=82, seen=date(2026, 8, 2))]
    candidates = [
        {"company": "Fresh AG", "role": "SOC Analyst"},
        {"company": "Fresh GmbH", "role": "SOC Analyst"},
    ]
    verdicts = classify_all(candidates, existing, ALIASES, TODAY)
    assert [v.outcome for v in verdicts] == ["in_backlog", "duplicate"]
