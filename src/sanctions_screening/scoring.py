"""Score a query name against one list name, token by token.

Names are compared as *bags of tokens*, not strings: "REZVANI, Ali",
"Ali Rezvani" and "Rezvani Ali" are the same name, and a list entry often
has a middle name or patronymic that the query lacks (or the other way
round). So:

1. Every query token is compared with every list token (``token_similarity``).
2. Pairs are assigned greedily, best first, each token used once; pairs
   below ``min_pair_similarity`` are not assigned at all.
3. The score is a weighted mean: matched pairs contribute their similarity,
   tokens left unmatched contribute 0 at a reduced weight. A token's weight
   is its length, cut down for particles ("al", "bin") and patronymics
   ("Petrovich", "Abishuly"), which list entries and customers include or
   omit inconsistently.

Greedy rather than optimal (Hungarian) assignment: names have 2 to 5 tokens,
the greedy result differs from the optimum only when two pairs tie, and every
step stays easy to explain to an analyst.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .normalize import ARABIC_ARTICLES, PARTICLES
from .phonetic import key as phonetic_key
from .similarity import jaro_winkler


@dataclass(frozen=True)
class ScoringParams:
    # Two tokens with the same phonetic key score at least this much.
    phonetic_floor: float = 0.90
    # Same, for short syllables (<= 4 letters, e.g. Chinese and Korean names:
    # "Wei"/"Vei", "Zhou"/"Ju") whose key is a single letter: weaker evidence.
    short_phonetic_floor: float = 0.85
    # An initial ("A") matching the first letter of a token ("Ali").
    initial_score: float = 0.80
    # Pairs below this are not a match at all: unrelated names still score
    # 0.70-0.78 on Jaro-Winkler ("Ivan"/"Jan" 0.72, "Rezvani"/"Ryan" 0.75),
    # and counting that as partial credit inflates scores of different people.
    min_pair_similarity: float = 0.80
    # Weight of "al", "bin", "van"... relative to a normal token.
    particle_weight: float = 0.3
    # Weight of a patronymic ("Petrovich", "Abishuly") relative to a normal token.
    patronymic_weight: float = 0.3
    # How much an unmatched token counts against the score, relative to a
    # matched one. The list side is cheaper: list entries carry middle names
    # that customers leave out, and the query side is what we must explain.
    unmatched_query_weight: float = 0.5
    unmatched_list_weight: float = 0.15


DEFAULT_PARAMS = ScoringParams()


@dataclass(frozen=True)
class TokenPair:
    query: str
    listed: str
    similarity: float
    how: str  # "exact", "article", "phonetic", "jaro-winkler", "initial"


@dataclass(frozen=True)
class NameScore:
    score: float
    pairs: tuple[TokenPair, ...]
    unmatched_query: tuple[str, ...]
    unmatched_list: tuple[str, ...]

    @property
    def strong_pairs(self) -> int:
        """Matched pairs of real name tokens (not particles, not initials)."""
        return sum(
            1
            for p in self.pairs
            if p.how != "initial" and p.similarity >= 0.85 and p.query not in PARTICLES
        )


def token_similarity(a: str, b: str, params: ScoringParams = DEFAULT_PARAMS) -> TokenPair:
    if a == b:
        return TokenPair(a, b, 1.0, "exact")
    if a in ARABIC_ARTICLES and b in ARABIC_ARTICLES:
        return TokenPair(a, b, 1.0, "article")
    if len(a) == 1 or len(b) == 1:
        initial = a[0] == b[0]
        return TokenPair(a, b, params.initial_score if initial else 0.0, "initial")
    jw = jaro_winkler(a, b)
    ka = phonetic_key(a)
    if ka and ka == phonetic_key(b):
        floor = (
            params.phonetic_floor
            if len(ka) >= 2
            else params.short_phonetic_floor
            if max(len(a), len(b)) <= 4
            else 0.0
        )
        if jw < floor:
            return TokenPair(a, b, floor, "phonetic")
    return TokenPair(a, b, jw, "jaro-winkler")


_PATRONYMIC = re.compile(r"(ovich|evich|ovna|evna|ichna|uly|ulu|kyzy|qyzy|kizi|qizi|oglu|ogly)$")


def is_patronymic(token: str) -> bool:
    return len(token) >= 6 and _PATRONYMIC.search(token) is not None


def token_weight(token: str, params: ScoringParams = DEFAULT_PARAMS) -> float:
    if token in PARTICLES:
        return len(token) * params.particle_weight
    if is_patronymic(token):
        return len(token) * params.patronymic_weight
    return float(len(token))


def score_names(
    query: tuple[str, ...],
    listed: tuple[str, ...],
    params: ScoringParams = DEFAULT_PARAMS,
) -> NameScore:
    if not query or not listed:
        return NameScore(0.0, (), query, listed)

    candidates = [
        (token_similarity(q, item, params), qi, li)
        for qi, q in enumerate(query)
        for li, item in enumerate(listed)
    ]
    # Best similarity first; on ties prefer the pair in the same position.
    candidates.sort(key=lambda c: (-c[0].similarity, abs(c[1] - c[2])))

    used_q: set[int] = set()
    used_l: set[int] = set()
    pairs: list[TokenPair] = []
    for pair, qi, li in candidates:
        if qi in used_q or li in used_l or pair.similarity < params.min_pair_similarity:
            continue
        used_q.add(qi)
        used_l.add(li)
        pairs.append(pair)

    unmatched_q = tuple(t for i, t in enumerate(query) if i not in used_q)
    unmatched_l = tuple(t for i, t in enumerate(listed) if i not in used_l)
    if not pairs:
        return NameScore(0.0, (), unmatched_q, unmatched_l)

    weights = [max(token_weight(p.query, params), token_weight(p.listed, params)) for p in pairs]
    matched = sum(p.similarity * w for p, w in zip(pairs, weights, strict=True))
    total = (
        sum(weights)
        + params.unmatched_query_weight * sum(token_weight(t, params) for t in unmatched_q)
        + params.unmatched_list_weight * sum(token_weight(t, params) for t in unmatched_l)
    )
    return NameScore(round(matched / total, 6), tuple(pairs), unmatched_q, unmatched_l)
