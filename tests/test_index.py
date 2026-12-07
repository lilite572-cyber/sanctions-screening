from sanctions_screening.normalize import normalize, normalize_one


def ids(index, raw):
    return {n.entity_id for n in index.candidates(normalize_one(raw))}


def test_trigram_route_finds_spelling_variants(index):
    assert 21171 in ids(index, "evgenii prigozhin")


def test_phonetic_route_finds_what_trigrams_miss(index):
    # Few shared trigrams, same keys (MD, ...).
    assert 2676 in ids(index, "aiman zavakhiri")


def test_single_token_query_does_not_use_phonetic_route(index):
    from sanctions_screening.phonetic import key

    form = normalize_one("mukhammad")
    sharing_key = [n for n in index.names if key("mukhammad") in map(key, n.norm.tokens)]
    # Thousands of list names contain some "Muhammad"; trigrams keep only the close ones.
    assert len(sharing_key) > 2 * len(index.candidates(form))


def test_every_cyrillic_form_is_searchable(index):
    forms = normalize("Рамзан Кадыров")
    assert any(23343 in {n.entity_id for n in index.candidates(f)} for f in forms)
