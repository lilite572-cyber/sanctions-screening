"""String similarity primitives.

* ``jaro_winkler`` scores two tokens. It was built for personal names (US
  Census record linkage): it forgives transpositions and rewards a shared
  prefix, which fits names, where the start is usually spelled right and the
  errors are in vowels and endings. Edit distance treats every position the
  same and scores short tokens harshly ("Ali" vs "Aly" is 1 edit out of 3).
* ``trigrams`` / ``trigram_similarity`` reproduce PostgreSQL's pg_trgm
  ``similarity()`` exactly, so the in-memory backend and the PostgreSQL
  backend choose the same candidates.
"""

from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=500_000)
def jaro_winkler(a: str, b: str, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler similarity in [0, 1] (Winkler, 1990)."""
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb:
        return 0.0

    window = max(max(la, lb) // 2 - 1, 0)
    a_flags = [False] * la
    b_flags = [False] * lb
    matches = 0
    for i, ch in enumerate(a):
        lo, hi = max(0, i - window), min(i + window + 1, lb)
        for j in range(lo, hi):
            if not b_flags[j] and b[j] == ch:
                a_flags[i] = b_flags[j] = True
                matches += 1
                break
    if not matches:
        return 0.0

    # Half the number of matched characters that are out of order.
    transpositions = 0
    j = 0
    for i in range(la):
        if a_flags[i]:
            while not b_flags[j]:
                j += 1
            if a[i] != b[j]:
                transpositions += 1
            j += 1
    t = transpositions / 2

    jaro = (matches / la + matches / lb + (matches - t) / matches) / 3
    prefix = 0
    for ca, cb in zip(a[:4], b[:4], strict=False):
        if ca != cb:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1 - jaro)


def trigrams(text: str) -> frozenset[str]:
    """Trigram set as pg_trgm builds it.

    pg_trgm splits the string into words (runs of alphanumerics), pads each
    word with two spaces in front and one behind, and collects every 3-char
    window. Input must already be normalized to ``[a-z0-9 ]`` (see
    ``normalize``); pg_trgm would lower-case it anyway.
    """
    out: set[str] = set()
    for word in text.split():
        padded = f"  {word} "
        for i in range(len(padded) - 2):
            out.add(padded[i : i + 3])
    return frozenset(out)


def trigram_similarity(a: str, b: str) -> float:
    """pg_trgm ``similarity(a, b)``: shared trigrams / all distinct trigrams."""
    ta, tb = trigrams(a), trigrams(b)
    if not ta or not tb:
        return 0.0
    shared = len(ta & tb)
    return shared / (len(ta) + len(tb) - shared)
