import pytest

from sanctions_screening.phonetic import key


@pytest.mark.parametrize(
    "group",
    [
        ["mukhammad", "muhammad", "mohammed", "mohamad"],
        ["yusuf", "iusuf", "yousef"],
        ["dzhamal", "djamal", "jamal"],
        ["khasan", "hasan", "hassan"],
        ["dmitriy", "dmitrii", "dmitry"],
        ["tsarev", "tzarev"],
    ],
)
def test_transliteration_variants_share_a_key(group):
    assert len({key(w) for w in group}) == 1


@pytest.mark.parametrize(("a", "b"), [("ivan", "jan"), ("ali", "omar"), ("petrov", "pavlov")])
def test_different_names_get_different_keys(a, b):
    assert key(a) != key(b)


def test_digits_and_empty():
    assert key("123") == ""
    assert key("") == ""
