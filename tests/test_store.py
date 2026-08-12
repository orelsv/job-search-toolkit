from datetime import date
from pathlib import Path

import pytest

from jobsearch.models import Application
from jobsearch.store import load, save


def test_load_empty_file_returns_empty_list(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text("applications: []\n", encoding="utf-8")
    assert load(p) == []


def test_round_trip_preserves_fields(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text("applications: []\n", encoding="utf-8")
    app = Application(
        company="Adatum Mobility",
        role="IT Security Engineer SOC/SIEM",
        status="applied",
        date_applied=date(2026, 8, 6),
        location="Ratingen",
        language="EN",
        job_link="https://example.invalid/adatum",
        channel="portal",
        source="LinkedIn",
        docs=["Alex_Muster_IT_Security_Engineer_Example.pdf"],
        response="pending",
        notes="",
    )
    save(p, [app])
    loaded = load(p)
    assert loaded == [app]
    assert loaded[0].date_applied == date(2026, 8, 6)


def test_load_rejects_unknown_status(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text(
        "applications:\n"
        "  - company: Foo\n"
        "    role: Bar\n"
        "    status: banana\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown status 'banana'"):
        load(p)


def test_load_rejects_unknown_response(tmp_path: Path):
    p = tmp_path / "applications.yaml"
    p.write_text(
        "applications:\n"
        "  - company: Foo\n"
        "    role: Bar\n"
        "    status: applied\n"
        "    response: maybe\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown response 'maybe'"):
        load(p)


def test_missing_file_raises_filenotfound(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path / "nope.yaml")


def test_lead_fields_survive_a_save_load_round_trip(tmp_path):
    from datetime import date

    from jobsearch.models import Application
    from jobsearch.store import load, save

    path = tmp_path / "apps.yaml"
    save(
        path,
        [
            Application(
                company="Fresh AG",
                role="SOC Analyst",
                status="lead",
                score=82,
                date_seen=date(2026, 8, 2),
                date_last_seen=date(2026, 8, 11),
            )
        ],
    )
    back = load(path)[0]
    assert back.score == 82
    assert back.date_seen == date(2026, 8, 2)
    assert back.date_last_seen == date(2026, 8, 11)


def test_skipped_is_a_valid_status():
    from jobsearch.models import Application

    app = Application(company="Fresh AG", role="SOC Analyst", status="skipped")
    assert app.status == "skipped"


def test_score_written_as_a_string_is_read_as_an_int(tmp_path):
    from jobsearch.store import load

    path = tmp_path / "apps.yaml"
    path.write_text(
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        '    score: "82"\n',
        encoding="utf-8",
    )
    assert load(path)[0].score == 82


def test_a_fractional_score_is_an_error_not_a_silent_truncation(tmp_path):
    from jobsearch.store import load

    path = tmp_path / "apps.yaml"
    path.write_text(
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: 8.5\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load(path)


def test_a_score_of_the_wrong_shape_raises_value_error_not_type_error(tmp_path):
    from jobsearch.store import load

    path = tmp_path / "apps.yaml"
    path.write_text(
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: [1, 2]\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load(path)


def test_a_boolean_score_is_rejected(tmp_path):
    from jobsearch.store import load

    path = tmp_path / "apps.yaml"
    path.write_text(
        "applications:\n"
        "  - company: Fresh AG\n"
        "    role: SOC Analyst\n"
        "    status: lead\n"
        "    score: true\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load(path)
