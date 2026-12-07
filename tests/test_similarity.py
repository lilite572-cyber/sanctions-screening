import pytest

from sanctions_screening.similarity import jaro_winkler, trigram_similarity, trigrams


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    # Reference values from Winkler (1990) / the usual textbook examples.
    [("martha", "marhta", 0.961), ("dwayne", "duane", 0.840), ("dixon", "dicksonx", 0.813)],
)
def test_jaro_winkler_reference_values(a, b, expected):
    assert jaro_winkler(a, b) == pytest.approx(expected, abs=1e-3)


def test_jaro_winkler_edges():
    assert jaro_winkler("abc", "abc") == 1.0
    assert jaro_winkler("abc", "") == 0.0
    assert jaro_winkler("abc", "xyz") == 0.0


def test_trigrams_match_pg_trgm_documentation():
    # PostgreSQL docs: show_trgm('cat') = {"  c"," ca","at ","cat"}
    assert trigrams("cat") == {"  c", " ca", "cat", "at "}


def test_trigram_similarity_ignores_word_order():
    assert trigram_similarity("rezvani ali", "ali rezvani") == 1.0
    assert 0 < trigram_similarity("ali rezvani", "ali rezvan") < 1
