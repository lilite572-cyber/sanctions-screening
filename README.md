# sanctions-screening

Name screening against the OFAC SDN list that understands Cyrillic (including
Kazakh letters) and transliteration variants, and explains every decision.

```
$ sanctions-screen screen "Айман аз-Завахири"
Айман аз-Завахири
  HIT: score 0.961 >= hit threshold 0.955 and 2 name tokens match.
  Best match: 'AL ZAWAHIRI, Dr. Ayman' (primary name of OFAC entry 2676, individual, programs SDGT).
  Query transliterated (informal): 'ayman az zavahiri'.
    az             ~ al             1.000  article
    ayman          ~ ayman          1.000  exact
    zavahiri       ~ zawahiri       0.933  jaro-winkler
```

Every query ends as **CLEAR**, **REVIEW** (an analyst looks) or **HIT** (a
strong match; the operation stops until it is cleared), with the matched list
entry, the token-by-token comparison and the transliteration used.

## Results

Benchmark: 2 500 labelled queries built from the real SDN list (snapshot of
2026-12-07, 39 888 names), split into dev and test **by person**. Thresholds
were derived on dev only; test was run once, after the code was final.

| | dev (tuning) | **test (held out)** |
|---|---:|---:|
| Queries: match / no-match | 758 / 526 | 742 / 474 |
| **Recall**: listed person flagged as REVIEW or HIT | 99.2% | **98.4%** |
| Auto-HIT on the right person | 77.2% | 74.5% |
| **False HIT** on people not on the list | 0 (0.0%) | **1 (0.2%)** |
| HIT on the wrong listed person | 0 | 1 |
| Review rate, people not on the list | 15.4% | 15.4% |
| … random people | 17.4% | 17.5% |
| … namesakes of listed people | 11.0% | 10.3% |

Speed: 5.8 ms per query in memory, 15.4 ms with the PostgreSQL backend
(single process on a 4-vCPU cloud VM, local PostgreSQL 16, test split). Both backends give identical results.

Recall on test by distortion: Cyrillic 98.0%, dropped middle name 98.0%,
spelling variant 98.0%, typo 96.4%, surname first 98.7%, Latin → Cyrillic →
Latin with ICAO 92.5% / informal 94.7%.

The test numbers are lower than dev, and below the 99% recall the review
threshold was tuned for. That gap is the honest estimate of how the tuned
thresholds generalise. See [Known weaknesses](#known-weaknesses) for what is
missed.

## How it works

```
query ──► normalize ──► one Latin form per transliteration scheme
                         │
                         ▼
              candidate retrieval (cheap, recall-oriented)
              pg_trgm similarity ≥ 0.2  OR  ≥ 2 shared phonetic keys
              (MemoryIndex: numpy inverted index │ PostgresBackend: GIN indexes)
                         │
                         ▼
              token-level scoring (Jaro-Winkler + phonetic floor,
              greedy pairing, weighted by token length)
                         │
                         ▼
              decision: CLEAR / REVIEW / HIT + explanation
```

### 1. Normalization: `normalize.py`, `translit.py`

NFKC, lower case, transliteration, removal of Latin diacritics, split on
anything that is not a letter or digit, removal of titles (Dr., Sheikh,
Colonel…). Apostrophes join rather than split (`T'ae-Ch'o'l` → `tae chol`).

The same Cyrillic name reaches a bank in different Latin spellings: the
passport (ICAO 9303) has *Iurii*, an English-language source *Yuriy*, the
customer writes *Yuri*. We cannot know which scheme the list used, so a
Cyrillic query is transliterated with **three schemes** (ICAO, BGN/PCGN-like,
informal) and the best match counts. Kazakh letters ә ғ қ ң ө ұ ү һ і map to
their Latin base letters (*Нұрсұлтан* → *nursultan*).

### 2. Phonetic key: `phonetic.py`

A "consonant skeleton" designed for transliteration, not English
pronunciation: first sound, then consonants only, with letters that schemes
swap folded together (kh/h/x, zh/j/dzh, ts/tz, q/k, w/v), and H dropped after
the first position.

    Mukhammad / Muhammad / Mohammed / Mohamad  -> MD
    Yusuf / Iusuf / Yousef                     -> ASF
    Dzhamal / Djamal / Jamal                   -> JML

Soundex and Metaphone encode English: Soundex keeps 4 characters and gives
*Khasan* (K250) and *Hasan* (H250) different codes; Metaphone applies English
rules (gh, ough). The variation in sanctions screening comes from romanising
Arabic, Persian and Cyrillic.

The key is used twice: to fetch candidates that trigrams miss, and as a
**floor** on token similarity (two tokens with the same key score at least
0.90).

### 3. Candidate retrieval: `index.py`, `pg_backend.py`

A list name is scored only if its **pg_trgm similarity** to the query is
≥ 0.2, or it shares **≥ 2 phonetic keys** with it. The trigram function is a
re-implementation of pg_trgm (same word padding, same set arithmetic, same
float4 rounding at the threshold). A test checks it against PostgreSQL's
`similarity()` on 400+ pairs, and another checks that both backends return
exactly the same candidates.

- pg_trgm's default threshold is 0.3, but list names carry patronymics and
  middle names that dilute the shared-trigram ratio (*Akmhed Dogaiev* vs
  *DOGAYEV, Akhmed Shamkhanovich* is 0.22). A missed sanctioned person costs
  far more than scoring a few extra candidates.
- The phonetic route is off for one-token queries: the key `MD` alone would
  pull in thousands of Muhammads.

### 4. Scoring: `scoring.py`, `similarity.py`

Names are compared as **bags of tokens**: *REZVANI, Ali* = *Ali Rezvani*.

- **Jaro-Winkler** per token pair. It was built for personal-name record
  linkage: it forgives transpositions and rewards a shared prefix, which fits
  names, where the start is usually right and the errors are in vowels and
  endings. Levenshtein treats every position the same and punishes short
  tokens (*Ali*/*Aly* is 1 edit out of 3).
- Pairs are matched **greedily**, best first. Pairs below 0.80 are not
  matched at all: unrelated names still score 0.70–0.78 on Jaro-Winkler
  (*Ivan*/*Jan* 0.72), and partial credit for them inflates scores of
  different people.
- Score = **weighted mean** of matched pairs, where unmatched tokens count as 0
  at reduced weight: ×0.5 on the query side, ×0.15 on the list side (list
  entries carry middle names customers omit). Weight is token length, ×0.3
  for particles (*al*, *bin*, *van*) and patronymics (*-ovich*, *-uly*,
  *-kyzy*). Arabic article forms (*al/az/ad/ash/el…*) are equivalent.

### 5. Decision: `screener.py`

| Decision | Rule |
|---|---|
| HIT | score ≥ 0.955 **and** ≥ 2 real name tokens match (or an exact one-word name of ≥ 5 letters, like *HAMAS*) |
| REVIEW | score ≥ 0.845 |
| CLEAR | otherwise |

The two-token rule exists because one shared token (*Mohammad*, *Ivanov*)
says nothing on a list of 7 500 people, however exact.

## How the benchmark and thresholds were built

`scripts/build_benchmark.py` (deterministic; CI checks that it reproduces the
committed file byte for byte):

- **1 500 match queries**: real SDN individuals (primary name or alias),
  with 0–2 distortions (typo, spelling variant, dropped middle name), word
  order changes, and 50% chance of Cyrillic or a Latin → Cyrillic → Latin
  round trip. The Latin → Cyrillic converter is deliberately **not** the
  inverse of the matcher's transliteration.
- **700 random people**: common Kazakh, Russian, Uzbek, Arabic, Persian,
  English, Turkish and Chinese names (Cyrillic for CIS names). A generated
  name is rejected if all its tokens occur in one list name: *Aleksandr
  Popov* **is** the listed *POPOV, Aleksandr Nikolaevich* minus the
  patronymic, and no name-only screener should call that a non-match.
- **300 namesakes**: a listed person's surname with a different given name
  (*Hassan Rezvani* vs *REZVANI, Ali*). REVIEW is acceptable; HIT would be a
  false accusation.
- Match queries that collide with a *different* listed person are dropped
  (*KIM, Song Chol* minus the middle name is *Song Kim*, a different listed
  person *KIM, Song*): they have no single right answer.

**Why split by person.** If the same person's distortions appear in dev and
test, tuning on dev learns how that person is spelled and test looks better
than it is. Splitting by SDN entry number (hash) keeps every person in one
split.

**Thresholds** (`sanctions-screen tune`, written to `thresholds.json`, and a
test checks they reproduce from dev):

- *review* = the highest value on a 0.005 grid that still flags 99% of dev
  match queries.
- *hit* = the first grid value above the highest HIT-eligible score of any
  dev non-match or wrong person, plus one grid step of margin. So: zero false
  HITs on dev by construction, and the margin is what protects test.

## Known weaknesses

- **Synthetic benchmark.** Distortions come from my own generator, not from
  real alerts. Real customer data has other error patterns, and the review
  rate on a real customer base (with far more Arabic and Persian names
  colliding with the list) will be higher.
- **The single test false HIT** is *Andrei Chernov* vs *CHEREZOV, Andrei*,
  score 0.955, exactly at the hit threshold: two common Russian tokens, one
  letter apart. Name-only matching cannot separate them, and the hit
  threshold is only as good as the dev negatives it saw.
- **Wrong-entity HIT**: *Zharko Veselinovic* hits the listed company *ZARKO
  VESELINOVIC B.I.* (0.965) a bit above the listed person (0.958). Both are on
  the list, so the customer is stopped either way, but the analyst sees the
  wrong record first.
- **Misses** (12 of 742 on test) cluster in: Spanish two-part surnames with
  one part dropped (*Djaime Duean* for *GONZALEZ DURAN, Jaime*), long Arabic
  names after a double transliteration (*Abdullakh Iakhia* for *Abdullah
  Yahya*: the key of *Iakhia* collapses to a single letter), and Burmese names
  with short syllables (*Mia Tun U* for *OO, Mya Tun*).
- **Vowel-blind key**: *Hassan* and *Hussein* get the same key (HSN), so they
  score at least 0.90 as tokens. The two-token rule and the hit threshold
  limit the damage, but it adds review work.
- **Names only.** Real screening also compares date of birth, nationality and
  ID numbers (they are in the SDN `Remarks` field); this project does not.
  That is the next thing that would cut the review rate.
- **Greedy pairing** can differ from the optimal assignment when two pairs
  tie. With 2–5 tokens per name it rarely matters, and it keeps the
  explanation simple.
- One list (OFAC SDN). The UN, EU and Kazakhstan's national lists have
  different formats; the loader would need an adapter per list.

## Usage

```bash
pip install -e ".[dev]"

sanctions-screen screen "Евгений Пригожин" "Ali Rezvani"
sanctions-screen screen "Рамзан Кадыров" --json
sanctions-screen screen "John Smith" --exit-code      # 0 CLEAR, 1 REVIEW, 2 HIT

sanctions-screen benchmark --split test                # the table above
sanctions-screen tune --write                          # re-derive thresholds from dev
python scripts/build_benchmark.py                      # rebuild the benchmark

# PostgreSQL backend (needs pg_trgm, which ships with PostgreSQL)
sanctions-screen pg-load --dsn postgresql://localhost/screening
sanctions-screen screen "Ali Rezvani" --dsn postgresql://localhost/screening
```

Tests: `pytest`. The PostgreSQL tests run when `SANCTIONS_PG_DSN` is set; CI
runs them against a `postgres:16` service container on Python 3.10, 3.12 and
3.13. CI also fails if the held-out test results drop below the current
level (recall < 98%, false HIT > 0.5%, review rate > 17%).

## Layout

```
src/sanctions_screening/
  translit.py     Cyrillic (incl. Kazakh) -> Latin, three schemes
  normalize.py    tokens, titles, particles, diacritics
  phonetic.py     transliteration-tolerant consonant key
  similarity.py   Jaro-Winkler, pg_trgm-compatible trigrams
  scoring.py      token pairing and the name score
  index.py        candidate retrieval in memory (numpy inverted index)
  pg_backend.py   candidate retrieval in PostgreSQL (pg_trgm + GIN)
  schema.sql      tables and indexes for the PostgreSQL backend
  screener.py     decision and explanation
  benchmark.py    metrics and threshold tuning
  cli.py          command line
  thresholds.json thresholds derived from dev
scripts/          benchmark generator and name pools
data/ofac/        SDN list snapshot (see SNAPSHOT.md)
data/benchmark/   2 500 labelled queries
```

## License

MIT. The OFAC data is a U.S. government work in the public domain.
