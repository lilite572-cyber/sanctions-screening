from sanctions_screening.normalize import normalize, normalize_one


def test_titles_dropped_punctuation_split():
    assert normalize_one("AL ZAWAHIRI, Dr. Ayman").tokens == ("al", "zawahiri", "ayman")


def test_apostrophes_join_instead_of_splitting():
    # Korean romanisation on the SDN list: RI, T'ae-Ch'o'l
    assert normalize_one("RI, T'ae-Ch'o'l").tokens == ("ri", "tae", "chol")


def test_latin_diacritics_and_special_letters():
    assert normalize_one("Müller-Łukasz Ørsted Straße").tokens == (
        "muller",
        "lukasz",
        "orsted",
        "strasse",
    )


def test_cyrillic_gives_one_form_per_distinct_scheme():
    forms = normalize("Ёлкин Евгений")
    texts = {f.text for f in forms}
    assert texts == {"elkin evgenii", "yolkin yevgeniy", "yolkin evgeniy"}
    assert {f.scheme for f in forms} == {"icao", "bgn", "informal"}


def test_empty_and_title_only_names_yield_nothing():
    assert normalize("") == []
    assert normalize("Dr.") == []
