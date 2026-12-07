"""Candidate retrieval: which list names are worth scoring at all.

Scoring every one of ~40 000 list names for every query is too slow, so a
cheap filter runs first. A list name becomes a candidate if either

* its pg_trgm similarity to the query is at least ``trigram_threshold``
  (0.2), or
* it shares at least ``min_shared_keys`` phonetic keys with the query
  (catches "Mukhammad" vs "MOHAMMED", which share few trigrams).

The phonetic route is off for one-token queries: a single common key such as
"MD" (Mohammed) would pull in thousands of names.

``CandidateBackend`` is the interface; ``MemoryIndex`` implements it with
inverted indexes, ``pg_backend.PostgresBackend`` with pg_trgm and a GIN index.
Both apply exactly the same rule, and a test checks they return the same set.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from .normalize import NormalizedName
from .ofac import ListName
from .phonetic import key as phonetic_key
from .similarity import trigrams


@dataclass(frozen=True)
class RetrievalParams:
    # pg_trgm's default is 0.3. List names carry patronymics and middle names
    # the query lacks, which dilutes the shared-trigram ratio: "Akmhed Dogaiev"
    # vs "DOGAYEV, Akhmed Shamkhanovich" is 0.22. Scoring is cheap compared to
    # a missed sanctioned person, so retrieval errs on the generous side.
    trigram_threshold: float = 0.2
    min_shared_keys: int = 2


DEFAULT_RETRIEVAL = RetrievalParams()


def name_keys(tokens: Iterable[str]) -> frozenset[str]:
    """Distinct phonetic keys of a name, ignoring keys too short to mean much."""
    return frozenset(k for k in (phonetic_key(t) for t in tokens) if len(k) >= 2)


class CandidateBackend(Protocol):
    def candidates(self, form: NormalizedName) -> Sequence[ListName]: ...


def _postings(rows: dict[str, list[int]]) -> dict[str, np.ndarray]:
    return {k: np.asarray(v, dtype=np.int32) for k, v in rows.items()}


class MemoryIndex:
    def __init__(self, names: Sequence[ListName], params: RetrievalParams = DEFAULT_RETRIEVAL):
        self.params = params
        self.names = list(names)
        n = len(self.names)
        tri_rows: dict[str, list[int]] = {}
        key_rows: dict[str, list[int]] = {}
        self._tri_count = np.zeros(n, dtype=np.int32)
        for pos, name in enumerate(self.names):
            tris = trigrams(name.norm.text)
            self._tri_count[pos] = len(tris)
            for t in tris:
                tri_rows.setdefault(t, []).append(pos)
            for k in name_keys(name.norm.tokens):
                key_rows.setdefault(k, []).append(pos)
        self._tri = _postings(tri_rows)
        self._keys = _postings(key_rows)

    def __len__(self) -> int:
        return len(self.names)

    def _count(self, postings: dict[str, np.ndarray], items: Iterable[str]) -> np.ndarray:
        hits = [postings[i] for i in items if i in postings]
        if not hits:
            return np.zeros(len(self.names), dtype=np.int32)
        return np.bincount(np.concatenate(hits), minlength=len(self.names))

    def candidates(self, form: NormalizedName) -> list[ListName]:
        q_tris = trigrams(form.text)
        shared = self._count(self._tri, q_tris)
        union = self._tri_count + len(q_tris) - shared
        sim = np.divide(shared, union, out=np.zeros(len(shared)), where=union > 0)
        # pg_trgm computes similarity as float4 and compares it with the
        # float8 threshold; round the same way so that a value sitting right
        # on the threshold is treated alike.
        mask = sim.astype(np.float32).astype(np.float64) >= self.params.trigram_threshold

        q_keys = name_keys(form.tokens)
        if len(q_keys) >= 2:
            need = min(self.params.min_shared_keys, len(q_keys))
            mask |= self._count(self._keys, q_keys) >= need

        return [self.names[i] for i in np.flatnonzero(mask)]
