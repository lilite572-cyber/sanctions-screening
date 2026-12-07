import pytest

from sanctions_screening.screener import CLEAR, HIT, REVIEW


@pytest.mark.parametrize(
    ("query", "entity_id"),
    [
        ("Евгений Пригожин", 21171),
        ("Рамзан Кадыров", 23343),
        ("Ayman al-Zawahiri", 2676),
        ("Айман аз-Завахири", 2676),
        ("Rezvani Ali", 39938),
    ],
)
def test_listed_people_are_hits(screener, query, entity_id):
    result = screener.screen(query)
    assert result.decision == HIT
    assert result.top.entity_id == entity_id


def test_kazakh_cyrillic_query(screener):
    result = screener.screen("Нұрсұлтан Назарбаев")  # a listed vessel
    assert result.decision == HIT
    assert result.top.matched_name == "NURSULTAN NAZARBAYEV"


def test_namesake_is_not_a_hit(screener):
    # Same surname as a listed person, different given name.
    assert screener.screen("Hassan Rezvani").decision != HIT


def test_unrelated_name_is_clear(screener):
    result = screener.screen("John Smith")
    assert result.decision == CLEAR
    assert result.explain()[0].startswith("CLEAR")


def test_one_matching_token_can_only_reach_review(screener):
    result = screener.screen("Mohammad")
    assert result.decision in (CLEAR, REVIEW)


def test_explanation_names_the_scheme_and_token_pairs(screener):
    lines = screener.screen("Евгений Пригожин").explain()
    text = "\n".join(lines)
    assert "PRIGOZHIN" in text
    assert "transliterated" in text
    assert "prigozhin" in text and "exact" in text


def test_json_output_is_serialisable(screener):
    import json

    data = screener.screen("Ali Rezvani").to_dict()
    assert json.loads(json.dumps(data))["decision"] == HIT
    assert data["matches"][0]["entity_id"] == 39938
