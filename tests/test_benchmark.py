import json
from collections import defaultdict

from sanctions_screening import benchmark
from sanctions_screening.benchmark import Scored
from sanctions_screening.screener import HIT, REVIEW, Thresholds


def test_splits_are_disjoint_by_person():
    rows = benchmark.load_queries()
    splits = defaultdict(set)
    for r in rows:
        if "entity_id" in r:
            splits[r["entity_id"]].add(r["split"])
    assert all(len(s) == 1 for s in splits.values())
    assert len(rows) == 2500


def test_tune_picks_review_for_target_recall_and_hit_above_worst_negative():
    rows = [
        Scored({"id": i, "kind": "match", "entity_id": i, "ops": ["x"]}, ((i, s, True),))
        for i, s in enumerate([0.99, 0.97, 0.95, 0.93, 0.70])
    ]
    rows.append(Scored({"id": 9, "kind": "random", "ops": []}, ((100, 0.94, True),)))
    t = benchmark.tune(rows, target_recall=0.8)
    assert t.review == 0.93  # one of five misses is allowed
    assert t.hit == 0.95  # first grid value above 0.94, plus one step of margin
    m = benchmark.evaluate(rows, t)
    assert m["recall"] == 0.8
    assert m["false_hits"] == 0


def test_decision_logic_of_scored_query():
    s = Scored({"id": 0, "kind": "random", "ops": []}, ((1, 0.97, False), (2, 0.96, True)))
    assert s.decision(Thresholds(0.9, 0.95)) == HIT  # the second match is eligible
    assert s.decision(Thresholds(0.9, 0.965)) == REVIEW


def test_committed_thresholds_were_tuned_on_dev(screener):
    saved = json.loads(benchmark.THRESHOLDS_FILE.read_text())
    assert saved["tuned_on"] == "dev"
    scored = benchmark.score_queries(screener, benchmark.load_queries(split="dev"))
    t = benchmark.tune(scored, saved["target_recall"])
    assert (t.review, t.hit) == (saved["review"], saved["hit"])
