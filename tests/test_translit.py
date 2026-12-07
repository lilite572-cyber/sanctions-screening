import pytest

from sanctions_screening.normalize import normalize
from sanctions_screening.translit import has_cyrillic, transliterate, variants


def test_kazakh_letters_map_to_latin_base_letters():
    assert transliterate("әғқңөұүһі", "icao") == "agknouuhi"
    assert transliterate("қ", "bgn") == "q"  # BGN keeps қ distinct from к


@pytest.mark.parametrize(
    ("scheme", "expected"),
    [("icao", "iurii"), ("bgn", "yuriy"), ("informal", "yuriy")],
)
def test_schemes_differ_where_real_documents_differ(scheme, expected):
    assert transliterate("юрий", scheme) == expected


def test_bgn_writes_word_initial_e_as_ye():
    assert transliterate("евгений", "bgn") == "yevgeniy"
    assert transliterate("елена петрова", "bgn") == "yelena petrova"


def test_variants_are_deduplicated_and_latin_passes_through():
    assert variants("ali rezvani") == ["ali rezvani"]
    assert len(variants("рамзан")) == 1  # no letter differs between schemes
    assert len(variants("юсуф")) == 2  # iusuf / yusuf


def test_kazakh_name_end_to_end():
    forms = normalize("Нұрсұлтан Әбішұлы Назарбаев")
    assert forms[0].tokens == ("nursultan", "abishuly", "nazarbaev")


def test_has_cyrillic():
    assert has_cyrillic("Ali Резвани")
    assert not has_cyrillic("Ali Rezvani")
