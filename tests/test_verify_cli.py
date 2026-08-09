import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "verify.py"
FIXTURES = REPO / "tests" / "fixtures"

# scripts/ is not a package (no __init__.py, by design), so verify.py is
# loaded directly from its file path to reach the module-level _check_links
# function for in-process testing below.
_spec = importlib.util.spec_from_file_location("verify_cli", SCRIPT)
verify_cli = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(verify_cli)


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
    r = _run(
        ["--pdf", str(FIXTURES / "notext.pdf"), "--html", str(FIXTURES / "good.html"), "--json"]
    )
    assert r.returncode == 1
    payload = json.loads(r.stdout)
    failed = {c["name"] for c in payload["checks"] if not c["passed"]}
    assert "text_extractable" in failed


def test_two_page_cv_exits_one_when_one_page_expected():
    r = _run(
        ["--pdf", str(FIXTURES / "twopage.pdf"), "--html", str(FIXTURES / "good.html"),
         "--pages", "1", "--json"]
    )
    assert r.returncode == 1
    payload = json.loads(r.stdout)
    failed = {c["name"] for c in payload["checks"] if not c["passed"]}
    assert "page_count" in failed


def test_unfilled_placeholder_in_html_exits_one(tmp_path: Path):
    bad = tmp_path / "bad.html"
    bad.write_text(
        (FIXTURES / "good.html").read_text(encoding="utf-8").replace(
            "Alex Muster", "{{NAME}}"
        ),
        encoding="utf-8",
    )
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(bad), "--json"])
    assert r.returncode == 1
    payload = json.loads(r.stdout)
    failed = {c["name"] for c in payload["checks"] if not c["passed"]}
    assert "no_placeholders_html" in failed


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
    r = _run(["--pdf", str(FIXTURES / "good.pdf"), "--html", str(padded), "--json"])
    assert r.returncode == 1
    payload = json.loads(r.stdout)
    failed = {c["name"] for c in payload["checks"] if not c["passed"]}
    assert "word_ratio" in failed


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


# Known gap: _check_links itself has no subprocess/CLI-level coverage here.
# Exercising the real --check-links path over the CLI would need either live
# network access or a local HTTP server, and this suite must not depend on
# the network. _check_links is instead covered directly, in-process, with
# httpx.head/httpx.get monkeypatched — see the tests below that call
# verify_cli._check_links() rather than going through the CLI.
def test_link_check_is_off_by_default():
    off = _run(
        ["--pdf", str(FIXTURES / "good.pdf"), "--html", str(FIXTURES / "good.html"), "--json"]
    )
    assert "links" not in {c["name"] for c in json.loads(off.stdout)["checks"]}


def test_check_links_all_unreachable_reports_no_network(monkeypatch):
    """No connectivity must not be reported as broken links."""

    def fake_head(url, timeout, follow_redirects):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "head", fake_head)

    html = '<a href="https://one.example">1</a><a href="https://two.example">2</a>'
    result = verify_cli._check_links(html, timeout=1.0)

    assert result.passed is False
    assert result.name == "links"
    assert "no network connectivity" in result.detail
    assert "2" in result.detail
    assert "bad status" not in result.detail


def test_check_links_bad_status_identifies_url(monkeypatch):
    def fake_head(url, timeout, follow_redirects):
        return httpx.Response(404, request=httpx.Request("HEAD", url))

    def fake_get(url, timeout, follow_redirects):
        return httpx.Response(404, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "head", fake_head)
    monkeypatch.setattr(httpx, "get", fake_get)

    html = '<a href="https://dead.example/page">link</a>'
    result = verify_cli._check_links(html, timeout=1.0)

    assert result.passed is False
    assert "https://dead.example/page" in result.detail
    assert "404" in result.detail


def test_check_links_mix_of_unreachable_and_bad_status_are_distinguishable(monkeypatch):
    def fake_head(url, timeout, follow_redirects):
        if "dead" in url:
            return httpx.Response(404, request=httpx.Request("HEAD", url))
        raise httpx.ConnectError("connection refused")

    def fake_get(url, timeout, follow_redirects):
        return httpx.Response(404, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "head", fake_head)
    monkeypatch.setattr(httpx, "get", fake_get)

    html = (
        '<a href="https://dead.example/page">dead</a>'
        '<a href="https://unreachable.example/page">unreachable</a>'
    )
    result = verify_cli._check_links(html, timeout=1.0)

    assert result.passed is False
    assert "https://dead.example/page" in result.detail
    assert "404" in result.detail
    assert "https://unreachable.example/page" in result.detail
    assert "ConnectError" in result.detail
    # both kinds must be reported under visibly different labels
    assert "dead" in result.detail
    assert "unreachable" in result.detail


def test_check_links_all_ok(monkeypatch):
    def fake_head(url, timeout, follow_redirects):
        return httpx.Response(200, request=httpx.Request("HEAD", url))

    monkeypatch.setattr(httpx, "head", fake_head)

    html = '<a href="https://ok.example/page">ok</a>'
    result = verify_cli._check_links(html, timeout=1.0)

    assert result.passed is True


def test_check_links_no_links_skips_requests(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("_check_links must not make a request when there are no links")

    monkeypatch.setattr(httpx, "head", boom)
    monkeypatch.setattr(httpx, "get", boom)

    result = verify_cli._check_links("<p>no links here</p>", timeout=1.0)

    assert result.passed is True


def _stub_httpx(monkeypatch, statuses: dict[str, int]):
    """Answer every request for a URL with a fixed status code."""
    def fake(url, timeout, follow_redirects):
        return httpx.Response(statuses[url], request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "head", fake)
    monkeypatch.setattr(httpx, "get", fake)


def test_a_site_refusing_automated_requests_is_not_a_dead_link(monkeypatch):
    """LinkedIn answers 999 to any non-browser request, and a LinkedIn URL is
    on nearly every technical CV. The host replied, so the link is not dead --
    failing the package on it would block a correct CV forever."""
    url = "https://www.linkedin.com/in/example"
    _stub_httpx(monkeypatch, {url: 999})
    result = verify_cli._check_links(f'<a href="{url}">x</a>', timeout=1.0)
    assert result.passed is True, result.detail
    assert "999" in result.detail
    assert "not verifiable" in result.detail


def test_a_gone_page_still_fails_next_to_a_blocked_one(monkeypatch):
    gone, blocked = "https://example.invalid/gone", "https://www.linkedin.com/in/example"
    _stub_httpx(monkeypatch, {gone: 410, blocked: 999})
    result = verify_cli._check_links(
        f'<a href="{gone}">a</a><a href="{blocked}">b</a>', timeout=1.0
    )
    assert result.passed is False
    assert "410" in result.detail
    assert "dead" in result.detail
