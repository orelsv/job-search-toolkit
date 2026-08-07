from pathlib import Path

from jobsearch.checks import (
    check_no_placeholders,
    check_pages,
    check_text_extractable,
    check_word_ratio,
    extract_links,
    extract_pdf,
    html_to_text,
    word_count,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_html_to_text_drops_tags_scripts_and_styles():
    html = (
        "<html><head><style>body{color:red}</style>"
        "<script>var x=1;</script></head>"
        "<body><h1>Alex Muster</h1><p>SOC&nbsp;Analyst</p></body></html>"
    )
    text = html_to_text(html)
    assert "Alex Muster" in text
    assert "SOC Analyst" in text
    assert "color:red" not in text
    assert "var x" not in text


def test_word_count_counts_whitespace_separated_tokens():
    assert word_count("one two   three\nfour") == 4
    assert word_count("   ") == 0


def test_check_pages_passes_on_match_and_fails_otherwise():
    assert check_pages(1, 1).passed is True
    bad = check_pages(2, 1)
    assert bad.passed is False
    assert "2" in bad.detail and "1" in bad.detail


def test_check_text_extractable_fails_on_empty_and_short_text():
    assert check_text_extractable("").passed is False
    assert check_text_extractable("x" * 10).passed is False
    assert check_text_extractable("x" * 500).passed is True


def test_check_word_ratio_catches_the_atsfriendly_inflation_case():
    """A parser reporting 4429 words for a 580-word CV must fail this check."""
    html_text = " ".join(["word"] * 580)
    inflated = " ".join(["word"] * 4429)
    result = check_word_ratio(inflated, html_text)
    assert result.passed is False
    assert "7.6" in result.detail or "ratio" in result.detail.lower()


def test_check_word_ratio_passes_within_tolerance():
    html_text = " ".join(["word"] * 580)
    close = " ".join(["word"] * 600)
    assert check_word_ratio(close, html_text).passed is True


def test_check_word_ratio_fails_when_html_has_no_words():
    assert check_word_ratio("some text here", "").passed is False


def test_check_no_placeholders_finds_unfilled_jinja_and_mustache():
    assert check_no_placeholders("Dear {{COMPANY}},", "letter").passed is False
    assert check_no_placeholders("Dear Acme,", "letter").passed is True


def test_extract_links_returns_http_urls_only():
    html = (
        '<a href="https://github.com/x">gh</a>'
        '<a href="mailto:a@b.c">mail</a>'
        '<a href="#anchor">anchor</a>'
        "<a href='http://example.invalid/y'>y</a>"
    )
    assert extract_links(html) == ["https://github.com/x", "http://example.invalid/y"]


def test_extract_pdf_reads_the_good_fixture():
    pages, text = extract_pdf(FIXTURES / "good.pdf")
    assert pages == 1
    assert "Alex Muster" in text


def test_extract_pdf_on_a_pdf_without_a_text_layer_returns_empty_text():
    pages, text = extract_pdf(FIXTURES / "notext.pdf")
    assert pages == 1
    assert text.strip() == ""


def test_extract_pdf_counts_two_pages():
    pages, _ = extract_pdf(FIXTURES / "twopage.pdf")
    assert pages == 2
