-- Schema for the PostgreSQL backend. Idempotent: safe to run on every load.
--
-- sdn_name.norm holds the normalized name ("rezvani ali"): the same string the
-- Python side builds, so pg_trgm's similarity() sees what trigram_similarity()
-- sees. sdn_name.keys holds the phonetic keys of its tokens.

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS sdn_entity (
    entity_id integer PRIMARY KEY,
    name      text    NOT NULL,
    sdn_type  text    NOT NULL,
    programs  text[]  NOT NULL,
    remarks   text    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sdn_name (
    name_id   integer PRIMARY KEY,
    entity_id integer NOT NULL REFERENCES sdn_entity (entity_id) ON DELETE CASCADE,
    raw       text    NOT NULL,
    kind      text    NOT NULL,
    norm      text    NOT NULL,
    keys      text[]  NOT NULL
);

-- GIN over trigrams serves the `norm % query` operator.
CREATE INDEX IF NOT EXISTS sdn_name_norm_trgm ON sdn_name USING gin (norm gin_trgm_ops);
-- GIN over the key array serves `keys && query_keys`.
CREATE INDEX IF NOT EXISTS sdn_name_keys ON sdn_name USING gin (keys);
