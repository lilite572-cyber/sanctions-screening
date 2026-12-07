"""Cyrillic -> Latin transliteration.

The same Cyrillic name reaches a bank in different Latin spellings: the
passport (ICAO 9303) writes "Iurii", a BGN/PCGN-style source writes "Yuriy",
and a customer filling in a form writes "Yuri". The sanctions list itself was
romanised by yet another person. We cannot know which scheme the list used,
so a Cyrillic query is turned into several Latin variants and each one is
screened; the best match wins.

Kazakh Cyrillic has nine extra letters (ә ғ қ ң ө ұ ү һ і). They are mapped to
their closest Latin base letter, because names on the list were romanised
without the 2021 Kazakh Latin diacritics ("Nursultan", not "Nūrsūltan").
"""

from __future__ import annotations

# Letters that are spelled the same way in every scheme we use.
_COMMON = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "з": "z",
    "и": "i",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ч": "ch",
    "ш": "sh",
    # Kazakh
    "ә": "a",
    "ғ": "g",
    "ң": "n",
    "ө": "o",
    "ұ": "u",
    "ү": "u",
    "һ": "h",
    "і": "i",
    # Ukrainian / Belarusian
    "ґ": "g",
    "ї": "yi",
    "ў": "u",
}

# ICAO Doc 9303, used in Russian and Kazakh passports since 2013.
ICAO = {
    **_COMMON,
    "ё": "e",
    "ж": "zh",
    "й": "i",
    "х": "kh",
    "ц": "ts",
    "щ": "shch",
    "ъ": "ie",
    "ю": "iu",
    "я": "ia",
    "қ": "k",
    "є": "ie",
}

# BGN/PCGN-like: what English-language sources (including OFAC) mostly use.
BGN = {
    **_COMMON,
    "ё": "yo",
    "ж": "zh",
    "й": "y",
    "х": "kh",
    "ц": "ts",
    "щ": "shch",
    "ъ": "",
    "ю": "yu",
    "я": "ya",
    "қ": "q",
    "є": "ye",
}

# Informal spelling seen in forms and in Central Asian / Arabic names
# ("Hasan", not "Khasan"; "Yusuf", not "Iusuf").
INFORMAL = {
    **_COMMON,
    "ё": "yo",
    "ж": "j",
    "й": "y",
    "х": "h",
    "ц": "ts",
    "щ": "sch",
    "ъ": "",
    "ю": "yu",
    "я": "ya",
    "қ": "k",
    "є": "ye",
}

SCHEMES: dict[str, dict[str, str]] = {"icao": ICAO, "bgn": BGN, "informal": INFORMAL}


def has_cyrillic(text: str) -> bool:
    return any("\u0400" <= ch <= "\u04ff" for ch in text)  # the Cyrillic block


def transliterate(text: str, scheme: str = "bgn") -> str:
    """Transliterate Cyrillic letters in ``text``; other characters pass through.

    ``text`` is expected to be lower-cased already.
    """
    table = SCHEMES[scheme]
    out = []
    for i, ch in enumerate(text):
        if scheme == "bgn" and ch == "е" and (i == 0 or not text[i - 1].isalpha()):
            out.append("ye")  # word-initial е: "Yelena", "Yevgeniy"
        else:
            out.append(table.get(ch, ch))
    return "".join(out)


def variants(text: str) -> list[str]:
    """All distinct Latin spellings of ``text`` (one, if it has no Cyrillic)."""
    if not has_cyrillic(text):
        return [text]
    seen: dict[str, None] = {}
    for scheme in SCHEMES:
        seen.setdefault(transliterate(text, scheme), None)
    return list(seen)
