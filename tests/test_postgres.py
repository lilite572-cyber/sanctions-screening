"""Checks against a real PostgreSQL with pg_trgm.

Skipped unless SANCTIONS_PG_DSN is set, e.g.
    SANCTIONS_PG_DSN=postgresql://postgres@localhost:5432/screening pytest -m postgres
CI runs them against a postgres:16 service container.
"""

import os
import random

import pytest

from sanctions_screening import benchmark, ofac
from sanctions_screening.normalize import normalize

DSN = os.environ.get("SANCTIONS_PG_DSN")
pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not DSN, reason="SANCTIONS_PG_DSN not set"),
]


@pytest.fixture(scope="module")
def pg(entities):
    psycopg = pytest.importorskip("psycopg")
    from sanctions_screening import pg_backend

    with psycopg.connect(DSN) as conn:
        pg_backend.load_list(conn, entities)
    backend = pg_backend.PostgresBackend.connect(DSN)
    yield backend
    backend.conn.close()


def sample_queries(n, seed=7):
    rows = benchmark.load_queries()
    return random.Random(seed).sample(rows, n)


def test_trigram_similarity_equals_pg_trgm(pg, entities):
    from sanctions_screening.similarity import trigram_similarity

    names = [n.norm.text for n in ofac.all_names(entities)]
    rng = random.Random(1)
    pairs = []
    for row in sample_queries(200):
        for form in normalize(row["query"])[:1]:
            pairs.append((form.text, rng.choice(names)))  # mostly unrelated
            pairs.append((form.text, form.text[::-1]))  # same letters, other trigrams
    pairs += [(rng.choice(names), rng.choice(names)) for _ in range(100)]
    with pg.conn.cursor() as cur:
        for a, b in pairs:
            cur.execute("SELECT similarity(%s, %s)", (a, b))
            assert cur.fetchone()[0] == pytest.approx(trigram_similarity(a, b), abs=1e-6), (a, b)
    assert len(pairs) >= 400


def test_candidates_equal_memory_index(pg, index):
    checked = 0
    for row in sample_queries(300):
        for form in normalize(row["query"]):
            mem = [n.name_id for n in index.candidates(form)]
            sql = [n.name_id for n in pg.candidates(form)]
            assert mem == sql, row["query"]
            checked += 1
    assert checked >= 300


def test_same_decisions_as_memory_backend(pg, screener):
    from sanctions_screening import pg_backend
    from sanctions_screening.screener import Screener

    pg_screener = Screener(pg, pg_backend.load_entities(pg.conn), screener.thresholds)
    for row in sample_queries(150, seed=11):
        a, b = screener.screen(row["query"]), pg_screener.screen(row["query"])
        assert (a.decision, a.top and a.top.entity_id, round(a.score, 6)) == (
            b.decision,
            b.top and b.top.entity_id,
            round(b.score, 6),
        ), row["query"]
