"""Evaluate the screener on the labelled benchmark and tune its thresholds.

Each query is screened once; what is kept is threshold-independent (every
candidate entity's score and whether it is HIT-eligible), so any pair of
thresholds can then be evaluated without re-screening.

Metrics:

* recall: share of ``match`` queries where the right SDN entity is flagged
  (REVIEW or HIT, with that entity among the flagged matches). Missing one is
  the costly error: a sanctioned person gets through.
* auto-HIT: share of ``match`` queries decided HIT on the right entity
  without an analyst.
* false HIT: share of non-matching queries (or matches attached to the wrong
  entity) decided HIT. A HIT blocks a customer, so this must stay at zero.
* review rate: share of non-matching queries sent to an analyst. This is the
  workload cost of the chosen recall.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .screener import CLEAR, HIT, REVIEW, THRESHOLDS_FILE, Screener, Thresholds

QUERIES_FILE = Path(__file__).resolve().parents[2] / "data" / "benchmark" / "queries.jsonl"
GRID = 0.005
EPS = 1e-9


@dataclass(frozen=True)
class Scored:
    """One benchmark query with its threshold-independent screening output."""

    row: dict
    # (entity_id, score, hit_eligible), best score first
    candidates: tuple[tuple[int, float, bool], ...]

    def decision(self, t: Thresholds) -> str:
        if not self.candidates or self.candidates[0][1] < t.review:
            return CLEAR
        if any(s >= t.hit and ok for _, s, ok in self.candidates):
            return HIT
        return REVIEW

    def hit_entities(self, t: Thresholds) -> set[int]:
        return {ent for ent, s, ok in self.candidates if s >= t.hit and ok}

    def wrong_hit(self, t: Thresholds) -> bool:
        """A match query HITs some other entity that outscores the right one.

        Two list entries can carry the same name (a person and their vessel,
        a re-designation); a HIT on both is correct, the name *is* listed.
        """
        target = self.target_score()
        return any(
            s >= t.hit and ok and s > target
            for e, s, ok in self.candidates
            if e != self.row["entity_id"]
        )

    def target_score(self) -> float:
        target = self.row.get("entity_id")
        return max((s for e, s, _ in self.candidates if e == target), default=0.0)


def load_queries(path: Path = QUERIES_FILE, split: str | None = None) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return [r for r in rows if split in (None, "all", r["split"])]


def score_queries(screener: Screener, rows: Iterable[dict]) -> list[Scored]:
    out = []
    for row in rows:
        found = screener.matches(row["query"])
        out.append(Scored(row, tuple((m.entity_id, m.score, m.hit_eligible) for m in found)))
    return out


def evaluate(scored: Sequence[Scored], t: Thresholds) -> dict:
    groups: dict[str, list[Scored]] = defaultdict(list)
    for s in scored:
        groups[s.row["kind"]].append(s)
    matches = groups["match"]
    negatives = groups["random"] + groups["hard"]

    def rate(n: int, d: int) -> float:
        return n / d if d else 0.0

    found = [s for s in matches if s.target_score() >= t.review]
    auto = [s for s in matches if s.row["entity_id"] in s.hit_entities(t)]
    wrong = [s for s in matches if s.wrong_hit(t)]
    false_hits = [s for s in negatives if s.decision(t) == HIT]

    def review_rate(rows: list[Scored]) -> float:
        return rate(sum(s.decision(t) == REVIEW for s in rows), len(rows))

    by_op: dict[str, list[bool]] = defaultdict(list)
    for s in matches:
        for op in s.row["ops"]:
            by_op[op].append(s.target_score() >= t.review)

    return {
        "queries": len(scored),
        "match_queries": len(matches),
        "negative_queries": len(negatives),
        "recall": rate(len(found), len(matches)),
        "auto_hit_rate": rate(len(auto), len(matches)),
        "wrong_entity_hits": len(wrong),
        "false_hit_rate": rate(len(false_hits), len(negatives)),
        "false_hits": len(false_hits),
        "review_rate_negatives": review_rate(negatives),
        "review_rate_random": review_rate(groups["random"]),
        "review_rate_hard": review_rate(groups["hard"]),
        "recall_by_op": {op: rate(sum(v), len(v)) for op, v in sorted(by_op.items())},
        "missed": [s.row["id"] for s in matches if s.target_score() < t.review],
        "false_hit_ids": [s.row["id"] for s in false_hits],
    }


def tune(scored: Sequence[Scored], target_recall: float = 0.99) -> Thresholds:
    """Pick thresholds from (dev) data.

    * review: the highest grid value that still flags ``target_recall`` of the
      match queries. Higher would miss more; lower only adds review work.
    * hit: the first grid value above the highest HIT-eligible score of any
      non-matching query or wrong entity (so no false HIT remains on dev),
      plus one more grid step as a safety margin for unseen data.

    ``EPS`` guards the grid arithmetic: 0.94 / 0.005 is 187.99999999999997
    in binary floating point, and a bare floor() would land one step low.
    """
    target_scores = sorted(s.target_score() for s in scored if s.row["kind"] == "match")
    allowed_misses = math.floor((1 - target_recall) * len(target_scores) + EPS)
    review = math.floor(target_scores[allowed_misses] / GRID + EPS) * GRID

    worst = 0.0
    for s in scored:
        is_match = s.row["kind"] == "match"
        floor = s.target_score() if is_match else -1.0
        for ent, score, ok in s.candidates:
            if ok and score > floor and not (is_match and ent == s.row["entity_id"]):
                worst = max(worst, score)
    hit = min(1.0, (math.floor(worst / GRID + EPS) + 2) * GRID)
    return Thresholds(review=round(review, 3), hit=round(max(hit, review), 3))


def write_thresholds(
    t: Thresholds, dev_metrics: dict, target_recall: float, path: Path = THRESHOLDS_FILE
) -> None:
    data = {
        "review": t.review,
        "hit": t.hit,
        "tuned_on": "dev",
        "target_recall": target_recall,
        "dev_recall": round(dev_metrics["recall"], 4),
        "dev_false_hit_rate": round(dev_metrics["false_hit_rate"], 4),
        "dev_review_rate_negatives": round(dev_metrics["review_rate_negatives"], 4),
    }
    path.write_text(json.dumps(data, indent=2) + "\n")


def format_report(name: str, m: dict, t: Thresholds) -> str:
    pct = lambda x: f"{100 * x:5.1f}%"  # noqa: E731
    lines = [
        f"== {name}: {m['queries']} queries ({m['match_queries']} match, "
        f"{m['negative_queries']} no-match); thresholds review={t.review} hit={t.hit}",
        f"recall (flagged, right entity) {pct(m['recall'])}",
        f"auto-HIT on right entity       {pct(m['auto_hit_rate'])}",
        f"false HIT (no-match)           {pct(m['false_hit_rate'])}  ({m['false_hits']})",
        f"HIT on wrong entity (match)    {m['wrong_entity_hits']}",
        f"review rate, all no-match      {pct(m['review_rate_negatives'])}",
        f"  random people                {pct(m['review_rate_random'])}",
        f"  namesakes of listed people   {pct(m['review_rate_hard'])}",
        "recall by distortion:",
    ]
    lines += [f"  {op:<20} {pct(r)}" for op, r in m["recall_by_op"].items()]
    return "\n".join(lines)
