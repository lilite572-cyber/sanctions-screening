"""Screen a name and return CLEAR / REVIEW / HIT with the reasons.

Decision rule, applied to the best-scoring list entity:

* ``HIT``     score >= ``hit`` threshold and at least two real name tokens
              match (or a one-word name matches exactly). Treated as a match
              that blocks the operation until it is cleared.
* ``REVIEW``  score >= ``review`` threshold. An analyst looks at it.
* ``CLEAR``   everything else.

The two-token rule exists because one shared token ("Mohammad", "Ivanov")
says almost nothing on a list of 7 500 people, however close the spelling.

Thresholds are not hand-picked: ``benchmark.tune`` derives them from the dev
split and writes ``thresholds.json``.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .index import CandidateBackend
from .normalize import NormalizedName, normalize
from .ofac import Entity, ListName
from .scoring import DEFAULT_PARAMS, NameScore, ScoringParams, score_names

THRESHOLDS_FILE = Path(__file__).with_name("thresholds.json")

CLEAR, REVIEW, HIT = "CLEAR", "REVIEW", "HIT"


@dataclass(frozen=True)
class Thresholds:
    review: float
    hit: float

    @classmethod
    def load(cls, path: Path = THRESHOLDS_FILE) -> Thresholds:
        data = json.loads(path.read_text())
        return cls(review=data["review"], hit=data["hit"])


@dataclass(frozen=True)
class Match:
    entity_id: int
    entity_name: str
    sdn_type: str
    programs: tuple[str, ...]
    matched_name: str
    name_kind: str
    query_form: str
    scheme: str
    detail: NameScore

    @property
    def score(self) -> float:
        return self.detail.score

    @property
    def hit_eligible(self) -> bool:
        d = self.detail
        if d.strong_pairs >= 2:
            return True
        # One-word names ("HAMAS"): only an exact, unambiguous match counts.
        return (
            len(d.pairs) == 1
            and not d.unmatched_query
            and not d.unmatched_list
            and d.pairs[0].how == "exact"
            and len(d.pairs[0].query) >= 5
        )


@dataclass
class Result:
    query: str
    decision: str
    thresholds: Thresholds
    matches: list[Match] = field(default_factory=list)

    @property
    def top(self) -> Match | None:
        return self.matches[0] if self.matches else None

    @property
    def score(self) -> float:
        return self.top.score if self.top else 0.0

    def explain(self) -> list[str]:
        t = self.thresholds
        top = self.top
        if top is None:
            return [f"{CLEAR}: no list name is similar enough to be a candidate."]
        lines = []
        if self.decision == HIT:
            lines.append(
                f"{HIT}: score {top.score:.3f} >= hit threshold {t.hit:.3f} "
                f"and {top.detail.strong_pairs} name tokens match."
            )
        elif self.decision == REVIEW:
            why = (
                f"score {top.score:.3f} >= hit threshold, but fewer than two name tokens match"
                if top.score >= t.hit
                else f"score {top.score:.3f} is between review {t.review:.3f} and hit {t.hit:.3f}"
            )
            lines.append(f"{REVIEW}: {why}.")
        else:
            lines.append(f"{CLEAR}: best score {top.score:.3f} < review threshold {t.review:.3f}.")
        lines.append(
            f"Best match: {top.matched_name!r} ({top.name_kind} name of OFAC entry "
            f"{top.entity_id}, {top.sdn_type}, programs {', '.join(top.programs) or '-'})."
        )
        if top.scheme != "latin":
            lines.append(f"Query transliterated ({top.scheme}): {top.query_form!r}.")
        for p in top.detail.pairs:
            lines.append(f"  {p.query:<14} ~ {p.listed:<14} {p.similarity:.3f}  {p.how}")
        if top.detail.unmatched_query:
            lines.append(f"  unmatched in query: {' '.join(top.detail.unmatched_query)}")
        if top.detail.unmatched_list:
            lines.append(f"  unmatched in list name: {' '.join(top.detail.unmatched_list)}")
        return lines

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "decision": self.decision,
            "score": round(self.score, 4),
            "thresholds": asdict(self.thresholds),
            "explanation": self.explain(),
            "matches": [
                {
                    "entity_id": m.entity_id,
                    "entity_name": m.entity_name,
                    "sdn_type": m.sdn_type,
                    "programs": list(m.programs),
                    "matched_name": m.matched_name,
                    "name_kind": m.name_kind,
                    "score": round(m.score, 4),
                    "hit_eligible": m.hit_eligible,
                }
                for m in self.matches
            ],
        }


class Screener:
    def __init__(
        self,
        backend: CandidateBackend,
        entities: Sequence[Entity],
        thresholds: Thresholds | None = None,
        params: ScoringParams = DEFAULT_PARAMS,
        max_matches: int = 5,
    ):
        self.backend = backend
        self.entities = {e.entity_id: e for e in entities}
        self.thresholds = thresholds or Thresholds.load()
        self.params = params
        self.max_matches = max_matches

    def _match(self, form: NormalizedName, name: ListName) -> Match:
        entity = self.entities[name.entity_id]
        return Match(
            entity_id=entity.entity_id,
            entity_name=entity.name,
            sdn_type=entity.sdn_type,
            programs=tuple(entity.programs),
            matched_name=name.raw,
            name_kind=name.kind,
            query_form=form.text,
            scheme=form.scheme,
            detail=score_names(form.tokens, name.norm.tokens, self.params),
        )

    def matches(self, query: str) -> list[Match]:
        """Best match per entity, best first, over all spellings of the query."""
        best: dict[int, Match] = {}
        for form in normalize(query):
            for name in self.backend.candidates(form):
                m = self._match(form, name)
                cur = best.get(m.entity_id)
                if cur is None or (m.score, m.hit_eligible) > (cur.score, cur.hit_eligible):
                    best[m.entity_id] = m
        return sorted(best.values(), key=lambda m: (-m.score, m.entity_id))

    def _is_hit(self, m: Match) -> bool:
        return m.score >= self.thresholds.hit and m.hit_eligible

    def decide(self, found: Sequence[Match]) -> str:
        if not found or found[0].score < self.thresholds.review:
            return CLEAR
        return HIT if any(self._is_hit(m) for m in found) else REVIEW

    def screen(self, query: str) -> Result:
        found = self.matches(query)
        decision = self.decide(found)
        if decision == HIT:
            # The match that makes it a HIT goes first, so the explanation is about it.
            found.sort(key=lambda m: not self._is_hit(m))
        shown = [m for m in found if m.score >= self.thresholds.review][: self.max_matches]
        if not shown and found:
            shown = found[:1]  # still show the nearest miss, for the explanation
        return Result(query, decision, self.thresholds, shown)
