"""Build the labelled benchmark from the committed SDN snapshot.

    python scripts/build_benchmark.py            # writes data/benchmark/queries.jsonl

Deterministic (fixed seed): re-running it on the same snapshot gives the same
file, byte for byte.

Three kinds of query:

* ``match``: a real SDN individual, distorted the way names get distorted
  between a sanctions list and a bank's customer record: written in Cyrillic,
  re-romanised with another scheme, a typo, a spelling variant, a dropped
  middle name, given name first.
* ``random``: a plausible person who is not on the list, built from common
  Kazakh, Russian, Uzbek, Arabic, Persian, English, Turkish and Chinese names.
* ``hard``: a listed person's surname with a different given name ("Hassan
  REZVANI" when the list has "REZVANI, Ali"): a namesake. Name-only screening
  may send it to REVIEW, but a HIT here is a false accusation.

Dev and test are split *by person*: every query about one SDN entity lands in
the same split, so tuning on dev cannot memorise how a test person is spelled.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from name_pools import CYRILLIC_CULTURES, FIRST, LAST  # noqa: E402

from sanctions_screening import ofac  # noqa: E402
from sanctions_screening.normalize import PARTICLES, normalize  # noqa: E402
from sanctions_screening.phonetic import key  # noqa: E402
from sanctions_screening.similarity import jaro_winkler  # noqa: E402
from sanctions_screening.translit import transliterate  # noqa: E402

SEED = 20261207
N_MATCH, N_RANDOM, N_HARD = 1500, 700, 300
OUT = ROOT / "data" / "benchmark" / "queries.jsonl"

# Latin -> Russian Cyrillic, longest pattern first. Deliberately *not* the
# inverse of translit.py: a real customer's Cyrillic spelling was not made
# by our transliterator either.
_TO_CYR = [
    ("shch", "щ"),
    ("sch", "щ"),
    ("zh", "ж"),
    ("kh", "х"),
    ("ts", "ц"),
    ("ch", "ч"),
    ("sh", "ш"),
    ("yu", "ю"),
    ("ya", "я"),
    ("yo", "ё"),
    ("ye", "е"),
    ("iu", "ю"),
    ("ia", "я"),
    ("ph", "ф"),
    ("th", "т"),
    ("gh", "г"),
    ("ou", "у"),
    ("ee", "и"),
    ("a", "а"),
    ("b", "б"),
    ("c", "к"),
    ("d", "д"),
    ("e", "е"),
    ("f", "ф"),
    ("g", "г"),
    ("h", "х"),
    ("i", "и"),
    ("j", "дж"),
    ("k", "к"),
    ("l", "л"),
    ("m", "м"),
    ("n", "н"),
    ("o", "о"),
    ("p", "п"),
    ("q", "к"),
    ("r", "р"),
    ("s", "с"),
    ("t", "т"),
    ("u", "у"),
    ("v", "в"),
    ("w", "в"),
    ("x", "кс"),
    ("z", "з"),
]
_VOWELS = set("aeiou")


def to_cyrillic(word: str) -> str:
    word = word.lower()
    out, i = [], 0
    while i < len(word):
        ch = word[i]
        if ch == "y" and not word.startswith(("ya", "yu", "yo", "ye"), i):
            prev = word[i - 1] if i else ""
            nxt = word[i + 1] if i + 1 < len(word) else ""
            out.append("й" if prev in _VOWELS or not nxt else "ы" if prev else "и")
            i += 1
            continue
        if ch == "e" and i == 0:
            out.append("э")
            i += 1
            continue
        for pat, cyr in _TO_CYR:
            if word.startswith(pat, i):
                out.append(cyr)
                i += len(pat)
                break
        else:
            out.append(ch)
            i += 1
    return "".join(out).capitalize()


def split_of(entity_or_text: int | str) -> str:
    digest = hashlib.sha256(str(entity_or_text).encode()).digest()
    return "dev" if digest[0] % 2 == 0 else "test"


def natural_order(raw: str) -> list[str]:
    """'REZVANI, Ali Reza' -> ['Ali', 'Reza', 'Rezvani']"""
    if "," in raw:
        last, _, first = raw.partition(",")
        words = first.split() + last.split()
    else:
        words = raw.split()
    return [w.strip(".'\"").capitalize() for w in words if w.strip(".'\"")]


def typo(word: str, rng: random.Random) -> str:
    if len(word) < 5:
        return word
    i = rng.randrange(1, len(word) - 1)  # keep the first letter: it is rarely wrong
    op = rng.choice(["delete", "insert", "substitute", "transpose"])
    letters = "aeiounrst"
    if op == "delete":
        return word[:i] + word[i + 1 :]
    if op == "insert":
        return word[:i] + rng.choice(letters) + word[i:]
    if op == "substitute":
        return word[:i] + rng.choice(letters) + word[i + 1 :]
    return word[: i - 1] + word[i] + word[i - 1] + word[i + 1 :]


_SPELLING = [
    ("ou", "u"),
    ("u", "ou"),
    ("iy", "y"),
    ("y", "i"),
    ("ii", "iy"),
    ("kh", "h"),
    ("ff", "v"),
    ("ov", "off"),
    ("ss", "s"),
    ("mm", "m"),
    ("ee", "i"),
    ("ei", "ey"),
    ("j", "dzh"),
    ("ya", "ia"),
    ("yu", "iu"),
    ("e", "a"),
    ("o", "u"),
    ("q", "k"),
]


def spelling_variant(word: str, rng: random.Random) -> str:
    low = word.lower()
    options = [(a, b) for a, b in _SPELLING if a in low[1:]]
    if not options:
        return word
    a, b = rng.choice(options)
    i = low.index(a, 1)
    return (low[:i] + b + low[i + len(a) :]).capitalize()


def make_match(entity: ofac.Entity, rng: random.Random) -> dict | None:
    def usable(n: ofac.ListName) -> bool:
        return sum(1 for t in n.norm.tokens if t not in PARTICLES) >= 2

    names = [n for n in entity.names if usable(n)]
    if not names:
        return None
    primary = [n for n in names if n.kind == "primary"]
    source = primary[0] if primary and rng.random() < 0.6 else rng.choice(names)
    words = natural_order(source.raw)
    ops: list[str] = []

    # Zero, one or two distortions, then word order, then script.
    n_distortions = rng.choices([0, 1, 2], weights=[3, 5, 2])[0]
    for op in rng.sample(["drop_middle", "spelling", "typo"], n_distortions):
        core = [i for i, w in enumerate(words) if w.lower() not in PARTICLES]
        if op == "drop_middle":
            if len(core) < 3:
                continue
            del words[rng.choice(core[1:-1])]
        else:
            i = rng.choice(core)
            fn = spelling_variant if op == "spelling" else typo
            words[i] = fn(words[i], rng).capitalize()
        ops.append(op)
    if rng.random() < 0.3:
        words = words[-1:] + words[:-1]
        ops.append("surname_first")

    script = rng.random()
    if script < 0.35:
        words = [to_cyrillic(w) for w in words]
        ops.append("cyrillic")
    elif script < 0.5:
        scheme = rng.choice(["icao", "informal"])
        words = [transliterate(to_cyrillic(w).lower(), scheme).capitalize() for w in words]
        ops.append(f"roundtrip_{scheme}")
    if not ops:
        ops.append("reformat")
    return {
        "query": " ".join(words),
        "label": "match",
        "kind": "match",
        "entity_id": entity.entity_id,
        "source_name": source.raw,
        "ops": ops,
    }


class ListKeys:
    """Detects that a generated 'negative' is in fact a listed name.

    A query is rejected as a negative if every one of its tokens appears,
    exactly or by phonetic key, in a single list name: "Aleksandr Popov" is
    the listed "POPOV, Aleksandr Nikolaevich" minus the patronymic, and
    name-only screening cannot (and should not) tell those apart.
    """

    def __init__(self, names: list[ofac.ListName]):
        self.entity_of = {n.name_id: n.entity_id for n in names}
        self.by_key: dict[str, set[int]] = {}
        for n in names:
            for k in self._keys(n.norm.tokens):
                self.by_key.setdefault(k, set()).add(n.name_id)

    @staticmethod
    def _keys(tokens: tuple[str, ...]) -> set[str]:
        return {key(t) or t for t in tokens if t not in PARTICLES}

    def entities_covering(self, query: str) -> set[int]:
        """Entities with a name that contains every token of ``query``."""
        out: set[int] = set()
        for form in normalize(query):
            postings = [self.by_key.get(k, set()) for k in self._keys(form.tokens)]
            if postings:
                out |= {self.entity_of[i] for i in set.intersection(*postings)}
        return out

    def collides(self, query: str, allowed_entity: int | None = None) -> bool:
        return bool(self.entities_covering(query) - {allowed_entity})


def make_random(rng: random.Random) -> dict:
    culture = rng.choice(sorted(FIRST))
    first, last = rng.choice(FIRST[culture]), rng.choice(LAST[culture])
    words = [first, last] if rng.random() < 0.6 else [last, first]
    ops = [culture]
    if culture in CYRILLIC_CULTURES and rng.random() < 0.6:
        words = [to_cyrillic(w) for w in words]
        ops.append("cyrillic")
    return {"query": " ".join(words), "label": "no_match", "kind": "random", "ops": ops}


def make_hard(entity: ofac.Entity, rng: random.Random) -> dict | None:
    words = natural_order(entity.name)
    core = [i for i, w in enumerate(words) if w.lower() not in PARTICLES]
    if len(core) < 2:
        return None
    surname = words[core[-1]]
    listed_tokens = {t for n in entity.names for t in n.norm.tokens}
    culture = rng.choice(sorted(FIRST))
    for _ in range(20):
        given = rng.choice(FIRST[culture])
        g = given.lower()
        if all(jaro_winkler(g, t) < 0.8 and key(g) != key(t) for t in listed_tokens):
            break
    else:
        return None
    words = [given, surname]
    ops = ["namesake"]
    if rng.random() < 0.35:
        words = [to_cyrillic(w) for w in words]
        ops.append("cyrillic")
    return {
        "query": " ".join(words),
        "label": "no_match",
        "kind": "hard",
        "entity_id": entity.entity_id,
        "source_name": entity.name,
        "ops": ops,
    }


def main() -> None:
    rng = random.Random(SEED)
    entities = ofac.load_snapshot()
    names = ofac.all_names(entities)
    guard = ListKeys(names)
    people = sorted((e for e in entities if e.sdn_type == "individual"), key=lambda e: e.entity_id)
    rng.shuffle(people)

    rows: list[dict] = []
    used: set[int] = set()
    for entity in people:
        if sum(r["kind"] == "match" for r in rows) >= N_MATCH:
            break
        row = make_match(entity, rng)
        # "KIM, Song Chol" minus its middle name is "Song Kim", which is a
        # *different* listed person, "KIM, Song". No name-only screener can
        # tell which one is meant, so such a query has no single right answer.
        if row and not guard.collides(row["query"], allowed_entity=entity.entity_id):
            rows.append(row)
            used.add(entity.entity_id)

    hard = 0
    for entity in people:
        if hard >= N_HARD:
            break
        if entity.entity_id in used:
            continue
        row = make_hard(entity, rng)
        if row and not guard.collides(row["query"]):
            rows.append(row)
            used.add(entity.entity_id)
            hard += 1

    seen: set[str] = set()
    while sum(r["kind"] == "random" for r in rows) < N_RANDOM:
        row = make_random(rng)
        if row["query"] in seen or guard.collides(row["query"]):
            continue
        seen.add(row["query"])
        rows.append(row)

    for i, row in enumerate(rows):
        row["id"] = i
        row["split"] = split_of(row.get("entity_id", row["query"]))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    by = {}
    for r in rows:
        by[(r["split"], r["kind"])] = by.get((r["split"], r["kind"]), 0) + 1
    print(f"wrote {len(rows)} queries to {OUT.relative_to(ROOT)}: {dict(sorted(by.items()))}")


if __name__ == "__main__":
    main()
