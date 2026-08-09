from pathlib import Path

from jobsearch.normalize import (
    canonical_company,
    load_aliases,
    normalize_company,
    normalize_role,
)


def test_case_and_whitespace_are_folded():
    assert normalize_company("  Adatum   Mobility ") == "adatum mobility"


def test_legal_suffixes_are_dropped():
    assert normalize_company("Litware AG") == "litware"
    assert normalize_company("beispielwerk GmbH") == "beispielwerk"
    assert normalize_company("Windkraft GmbH & Co. KG") == "windkraft"


def test_ampersand_becomes_and():
    assert normalize_company("Baker & Vance") == normalize_company("Baker and Vance")


def test_german_diacritics_are_folded():
    assert normalize_company("Müller Größe") == normalize_company("Mueller Groesse")


def test_company_that_is_only_a_suffix_is_not_emptied():
    # "AG" alone must not normalize to the empty string
    assert normalize_company("AG") == "ag"


def test_normalize_role_folds_punctuation():
    assert normalize_role("IT-Security Engineer (SOC/SIEM)") == "it security engineer soc siem"


def test_load_aliases_maps_every_member_to_the_first(tmp_path: Path):
    p = tmp_path / "aliases.yaml"
    p.write_text(
        "groups:\n"
        "  - [Fabrikam, Northwind]\n"
        "  - [Foo GmbH, Bar AG, Baz]\n",
        encoding="utf-8",
    )
    aliases = load_aliases(p)
    assert aliases["fabrikam"] == "fabrikam"
    assert aliases["northwind"] == "fabrikam"
    assert aliases["bar"] == "foo"
    assert aliases["baz"] == "foo"


def test_canonical_company_resolves_the_real_case(tmp_path: Path):
    p = tmp_path / "aliases.yaml"
    p.write_text("groups:\n  - [Fabrikam, Northwind]\n", encoding="utf-8")
    aliases = load_aliases(p)
    assert canonical_company("Northwind GmbH", aliases) == "fabrikam"
    assert canonical_company("Fabrikam", aliases) == "fabrikam"
    assert canonical_company("Unrelated AG", aliases) == "unrelated"


def test_missing_alias_file_yields_empty_map(tmp_path: Path):
    assert load_aliases(tmp_path / "absent.yaml") == {}


def test_and_between_ordinary_words_is_kept():
    assert normalize_company("Marks & Spencer") == "marks and spencer"


def test_and_does_not_collapse_distinct_companies():
    assert normalize_company("Marks & Spencer") != normalize_company("Marks Spencer")


def test_and_between_legal_suffixes_is_dropped():
    assert normalize_company("Windkraft GmbH & Co. KG") == "windkraft"


def test_leading_and_is_kept():
    assert normalize_company("And Partners") == "and partners"


def test_german_gender_markers_do_not_split_a_role_in_two():
    """Every German listing carries (m/w/d); the same job appears in one
    channel with it and in another without. Both must dedupe together."""
    base = normalize_role("SOC Analyst")
    for variant in (
        "SOC Analyst (m/w/d)",
        "SOC Analyst m/w/d",
        "SOC Analyst (w/m/d)",
        "SOC Analyst (m/f/d)",
        "SOC Analyst (d/m/w)",
        "SOC Analyst (all genders)",
    ):
        assert normalize_role(variant) == base, variant


def test_gender_marker_stripping_does_not_eat_real_words():
    assert normalize_role("IT/OT Security Engineer") == "it ot security engineer"
    assert normalize_role("Analyst Level 2/3") == "analyst level 2 3"
