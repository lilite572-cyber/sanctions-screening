"""Transliteration-tolerant phonetic key ("consonant skeleton").

Why not Soundex or Metaphone: both encode *English* pronunciation. Soundex
keeps only four characters and puts "Kh" and "H" into different classes;
Metaphone has English rules for "gh", "ough" and so on. The variation we see
in sanctions screening comes from romanising Arabic, Persian and Cyrillic
names, not from English spelling:

    Mukhammad / Muhammad / Mohammed / Mohamad  -> MD
    Yusuf / Iusuf / Yousef (Cyrillic Ю)        -> ASF
    Dzhamal / Djamal / Jamal                   -> JML
    Tsarev / Tzarev                            -> SRV
    Khasan / Hasan / Hassan                    -> HSN

The key keeps the first sound (vowels and Y collapse to "A"), then only the
consonants, with letters that schemes swap for each other folded into one
class, and repeated letters collapsed. H is dropped after the first position
because Cyrillic Х is "kh" in one scheme, "h" in another and silent in
English renderings of Arabic names.

The key is used twice: to fetch candidates that trigrams miss, and as a floor
on token similarity when two tokens share a key.
"""

from __future__ import annotations

from functools import lru_cache

# Applied in order; longer patterns first.
_DIGRAPHS = (
    ("shch", "S"),
    ("sch", "S"),
    ("tch", "C"),
    ("dzh", "J"),
    ("dj", "J"),
    ("zh", "J"),
    ("kh", "H"),
    ("gh", "G"),
    ("ph", "F"),
    ("th", "T"),
    ("dh", "D"),
    ("sh", "S"),
    ("ch", "C"),
    ("ts", "S"),
    ("tz", "S"),
    ("ck", "K"),
    ("ce", "Se"),
    ("ci", "Si"),
    ("cy", "Sy"),
)

_LETTERS = {
    "b": "B",
    "c": "K",
    "d": "D",
    "f": "F",
    "g": "G",
    "h": "H",
    "j": "J",
    "k": "K",
    "l": "L",
    "m": "M",
    "n": "N",
    "p": "P",
    "q": "K",
    "r": "R",
    "s": "S",
    "t": "T",
    "v": "V",
    "w": "V",
    "x": "KS",
    "z": "S",
}
_VOWELS = set("aeiouy")


@lru_cache(maxsize=200_000)
def key(token: str) -> str:
    """Phonetic key of a lower-case ``[a-z0-9]`` token. Digits are dropped."""
    word = "".join(ch for ch in token if ch.isalpha())
    if not word:
        return ""
    for pattern, repl in _DIGRAPHS:
        word = word.replace(pattern, repl)

    out: list[str] = []
    for i, ch in enumerate(word):
        if ch in _VOWELS:
            if i == 0:
                out.append("A")
            continue
        code = ch if ch.isupper() else _LETTERS.get(ch, "")
        if code == "H" and i > 0:
            continue
        for c in code:
            if not out or out[-1] != c:
                out.append(c)
    return "".join(out)
