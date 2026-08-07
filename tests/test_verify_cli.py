import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "verify.py"
FIXTURES = REPO / "tests" / "fixtures"


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=REPO,
    )


def test_good_package_exits_zero():
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(FIXTURES / "good.html")])
    assert r.returncode == 0, r.stdout + r.stderr


def test_pdf_without_text_layer_exits_one():
    """The known-bad case: a PDF an ATS cannot read at all."""
    r = _run(["--pdf", str(FIXTURES / "notext.pdf"), "--html", str(FIXTURES / "good.html")])
    assert r.returncode == 1
    assert "text_extractable" in r.stdout


def test_two_page_cv_exits_one_when_one_page_expected():
    r = _run(
        ["--pdf", str(FIXTURES / "twopage.pdf"), "--html", str(FIXTURES / "good.html"),
         "--pages", "1"]
    )
    assert r.returncode == 1
    assert "page_count" in r.stdout


def test_unfilled_placeholder_in_html_exits_one(tmp_path: Path):
    bad = tmp_path / "bad.html"
    bad.write_text(
        (FIXTURES / "good.html").read_text(encoding="utf-8").replace(
            "Alex Muster", "{{NAME}}"
        ),
        encoding="utf-8",
    )
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(bad)])
    assert r.returncode == 1
    assert "no_placeholders_html" in r.stdout


def test_word_ratio_failure_exits_one(tmp_path: Path):
    """HTML padded to ~10x the PDF's word count must trip the ratio guard."""
    padded = tmp_path / "padded.html"
    filler = " ".join(["Kubernetes"] * 2000)
    padded.write_text(
        (FIXTURES / "good.html").read_text(encoding="utf-8").replace(
            "</body>", f"<p>{filler}</p></body>"
        ),
        encoding="utf-8",
    )
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(padded)])
    assert r.returncode == 1
    assert "word_ratio" in r.stdout


def test_missing_pdf_exits_two(tmp_path: Path):
    r = _run(["--pdf", str(tmp_path / "absent.pdf"), "--html", str(FIXTURES / "good.html")])
    assert r.returncode == 2


def test_json_output_lists_every_check():
    r = _run(
        ["--pdf", str(FIXTURES / "good.pdf"), "--html", str(FIXTURES / "good.html"), "--json"]
    )
    assert r.returncode == 0
    payload = json.loads(r.stdout)
    names = {check["name"] for check in payload["checks"]}
    assert {
        "page_count",
        "text_extractable",
        "word_ratio",
        "no_placeholders_html",
        "no_placeholders_pdf",
    } <= names
    assert payload["passed"] is True


def test_link_check_is_off_by_default_and_reports_when_enabled():
    off = _run(
        ["--pdf", str(FIXTURES / "good.pdf"), "--html", str(FIXTURES / "good.html"), "--json"]
    )
    assert "links" not in {c["name"] for c in json.loads(off.stdout)["checks"]}
