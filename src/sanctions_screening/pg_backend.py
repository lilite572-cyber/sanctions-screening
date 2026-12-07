"""PostgreSQL backend: candidate retrieval with pg_trgm and GIN indexes.

For a list that lives in the bank's database, or one too large to keep in
every worker's memory. Retrieval happens in SQL; scoring and the decision
stay in Python (``Screener``), so both backends explain decisions the same
way. ``tests/test_postgres.py`` checks that this backend returns exactly the
candidates ``MemoryIndex`` returns.

Needs the optional dependency: ``pip install "sanctions-screening[postgres]"``.
"""

from __future__ import annotations

from collections.abc import Sequence
from importlib import resources

from .index import DEFAULT_RETRIEVAL, RetrievalParams, name_keys
from .normalize import NormalizedName
from .ofac import Entity, ListName

try:
    import psycopg
except ImportError:  # pragma: no cover - exercised only without the extra
    psycopg = None

CANDIDATES_SQL = """
SELECT name_id, entity_id, raw, kind, norm
FROM sdn_name
WHERE norm %% %(q)s
UNION
SELECT name_id, entity_id, raw, kind, norm
FROM sdn_name
WHERE %(use_keys)s
  AND keys && %(keys)s::text[]
  AND cardinality(ARRAY(SELECT unnest(keys) INTERSECT SELECT unnest(%(keys)s::text[])))
      >= %(need)s
ORDER BY name_id
"""


def _require_psycopg() -> None:
    if psycopg is None:
        raise RuntimeError('PostgreSQL backend needs psycopg: pip install "psycopg[binary]"')


def schema_sql() -> str:
    return resources.files("sanctions_screening").joinpath("schema.sql").read_text()


def load_list(conn, entities: Sequence[Entity]) -> int:
    """(Re)load the list into the database. Returns the number of names."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(schema_sql())
        cur.execute("TRUNCATE sdn_entity CASCADE")
        with cur.copy(
            "COPY sdn_entity (entity_id, name, sdn_type, programs, remarks) FROM STDIN"
        ) as copy:
            for e in entities:
                copy.write_row((e.entity_id, e.name, e.sdn_type, e.programs, e.remarks))
        n = 0
        with cur.copy(
            "COPY sdn_name (name_id, entity_id, raw, kind, norm, keys) FROM STDIN"
        ) as copy:
            for e in entities:
                for name in e.names:
                    keys = sorted(name_keys(name.norm.tokens))
                    copy.write_row(
                        (name.name_id, e.entity_id, name.raw, name.kind, name.norm.text, keys)
                    )
                    n += 1
        cur.execute("ANALYZE sdn_entity")
        cur.execute("ANALYZE sdn_name")
    return n


def load_entities(conn) -> list[Entity]:
    """Rebuild the in-memory entity records (needed by ``Screener``) from the database."""
    with conn.cursor() as cur:
        cur.execute("SELECT entity_id, name, sdn_type, programs, remarks FROM sdn_entity")
        entities = {
            row[0]: Entity(row[0], row[1], row[2], list(row[3]), row[4]) for row in cur.fetchall()
        }
        cur.execute("SELECT name_id, entity_id, raw, kind, norm FROM sdn_name ORDER BY name_id")
        for name_id, entity_id, raw, kind, norm in cur.fetchall():
            entities[entity_id].names.append(
                ListName(
                    name_id, entity_id, raw, kind, NormalizedName(tuple(norm.split()), "latin")
                )
            )
    return list(entities.values())


class PostgresBackend:
    def __init__(self, conn, params: RetrievalParams = DEFAULT_RETRIEVAL):
        _require_psycopg()
        self.conn = conn
        self.params = params
        with conn.cursor() as cur:
            # The `%` operator compares against this setting (default 0.3).
            cur.execute(
                "SELECT set_config('pg_trgm.similarity_threshold', %s, false)",
                (str(params.trigram_threshold),),
            )

    @classmethod
    def connect(cls, dsn: str, params: RetrievalParams = DEFAULT_RETRIEVAL) -> PostgresBackend:
        _require_psycopg()
        return cls(psycopg.connect(dsn, autocommit=True), params)

    def candidates(self, form: NormalizedName) -> list[ListName]:
        keys = sorted(name_keys(form.tokens))
        args = {
            "q": form.text,
            "use_keys": len(keys) >= 2,
            "keys": keys,
            "need": min(self.params.min_shared_keys, len(keys)),
        }
        with self.conn.cursor() as cur:
            cur.execute(CANDIDATES_SQL, args)
            rows = cur.fetchall()
        return [
            ListName(name_id, entity_id, raw, kind, NormalizedName(tuple(norm.split()), "latin"))
            for name_id, entity_id, raw, kind, norm in rows
        ]
