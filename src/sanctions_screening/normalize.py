"""Turn a raw name into comparable tokens.

Pipeline: Unicode NFKC -> lower case -> Cyrillic transliteration (one output
per scheme) -> strip Latin diacritics -> split on anything that is not a
letter or digit -> drop titles. The result is plain ``[a-z0-9]`` tokens, which
is also exactly the alphabet pg_trgm sees, so the Python and PostgreSQL
backends compare the same strings.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from . import translit

# Honorifics and ranks that appear in list entries ("AL ZAWAHIRI, Dr. Ayman")
# but say nothing about identity.
TITLES = frozenset(
    "dr mr mrs ms miss prof sir sheikh shaikh shaykh sheik haji hajji hadji mullah "
    "mulla maulana maulvi imam general gen colonel col major maj captain capt "
    "lieutenant lt".split()
)

# Name particles: kept (they help to tell "Abd al Rahman" from "Abd Rahman"
# apart in trigrams) but count for little in the token score.
PARTICLES = frozenset(
    "al el ul ad ar as ash at ath adh az bin ben ibn bint binti abu abou de da del "
    "della di du van von der den la le".split()
)

# Forms of the Arabic article "al": before "sun letters" it assimilates
# (az-Zawahiri, ad-Din, ash-Shami), and romanisations write it as "el" or "ul".
ARABIC_ARTICLES = frozenset(["al", "el", "ul", "ad", "ar", "as", "ash", "at", "ath", "adh", "az"])

# Latin letters that NFKD does not decompose into base + combining mark.
_SPECIAL = str.maketrans(
    {
        "ß": "ss",
        "æ": "ae",
        "œ": "oe",
        "ø": "o",
        "ł": "l",
        "đ": "d",
        "ð": "d",
        "þ": "th",
        "ı": "i",
        "ħ": "h",
        "ŀ": "l",
    }
)

_SPLIT = re.compile(r"[^a-z0-9]+")
# Apostrophes join, they do not separate: "T'ae-Ch'o'l" -> "tae chol",
# "O'Brien" -> "obrien", Cyrillic-style "Kar'ev" -> "karev".
_APOSTROPHES = re.compile(r"['\u2018\u2019\u02bc\u02bb`\u00b4]")


def strip_diacritics(text: str) -> str:
    text = text.translate(_SPECIAL)
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def tokenize(latin: str) -> tuple[str, ...]:
    latin = _APOSTROPHES.sub("", latin)
    tokens = (t for t in _SPLIT.split(strip_diacritics(latin)) if t)
    return tuple(t for t in tokens if t not in TITLES)


@dataclass(frozen=True)
class NormalizedName:
    tokens: tuple[str, ...]
    scheme: str  # which transliteration produced it ("latin" if none was needed)

    @property
    def text(self) -> str:
        """Space-joined tokens: the string stored in, and sent to, pg_trgm."""
        return " ".join(self.tokens)


def normalize(raw: str) -> list[NormalizedName]:
    """Every distinct normalized spelling of ``raw``.

    A Latin name yields one result. A Cyrillic name yields up to one per
    transliteration scheme, deduplicated.
    """
    text = unicodedata.normalize("NFKC", raw).lower()
    if not translit.has_cyrillic(text):
        tokens = tokenize(text)
        return [NormalizedName(tokens, "latin")] if tokens else []
    out: dict[tuple[str, ...], NormalizedName] = {}
    for scheme in translit.SCHEMES:
        tokens = tokenize(translit.transliterate(text, scheme))
        if tokens and tokens not in out:
            out[tokens] = NormalizedName(tokens, scheme)
    return list(out.values())


def normalize_one(raw: str) -> NormalizedName | None:
    """Single normalized form, for list entries (which are already Latin)."""
    forms = normalize(raw)
    return forms[0] if forms else None
