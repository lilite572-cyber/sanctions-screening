from sanctions_screening.scoring import is_patronymic, score_names, token_similarity


def test_word_order_does_not_matter():
    assert score_names(("ali", "rezvani"), ("rezvani", "ali")).score == 1.0


def test_missing_middle_name_costs_little_extra_query_token_costs_more():
    missing_in_query = score_names(("ali", "rezvani"), ("rezvani", "ali", "reza")).score
    extra_in_query = score_names(("ali", "reza", "rezvani"), ("rezvani", "ali")).score
    assert 0.9 < missing_in_query < 1.0
    assert extra_in_query < missing_in_query


def test_unrelated_tokens_get_no_partial_credit():
    # "Ivan"/"Jan" is 0.72 on Jaro-Winkler; it must not count as a match.
    result = score_names(("ivan", "petrov"), ("jan", "petrov"))
    assert [p.listed for p in result.pairs] == ["petrov"]
    assert result.unmatched_query == ("ivan",)


def test_phonetic_floor_and_article_equivalence():
    assert token_similarity("mukhammad", "mohammed").how == "phonetic"
    assert token_similarity("az", "al").similarity == 1.0


def test_patronymic_weighs_less():
    assert is_patronymic("petrovich") and is_patronymic("abishuly")
    assert not is_patronymic("ivanov")
    with_patronymic = score_names(("ivan", "sidorov"), ("ivan", "petrovich", "sidorov")).score
    with_middle = score_names(("ivan", "sidorov"), ("ivan", "aleksandr", "sidorov")).score
    assert with_patronymic > with_middle


def test_one_shared_token_is_not_a_strong_match():
    assert score_names(("hassan", "rezvani"), ("hassan", "abu")).strong_pairs == 1
