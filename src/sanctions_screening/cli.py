"""Command line: ``sanctions-screen {screen,benchmark,tune,pg-load}``.

sanctions-screen screen "Евгений Пригожин"
sanctions-screen screen "Ali Rezvani" --json
sanctions-screen benchmark --split test
sanctions-screen benchmark --split test --min-recall 0.98 --max-false-hit 0
sanctions-screen tune                      # re-derive thresholds from dev
sanctions-screen pg-load --dsn postgresql://localhost/screening
sanctions-screen screen "Ali Rezvani" --dsn postgresql://localhost/screening
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import benchmark, ofac
from .index import MemoryIndex
from .screener import Screener, Thresholds


def _entities(args: argparse.Namespace) -> list[ofac.Entity]:
    if args.sdn:
        return ofac.load(Path(args.sdn), Path(args.alt) if args.alt else None)
    return ofac.load_snapshot()


def _screener(args: argparse.Namespace, thresholds: Thresholds | None = None) -> Screener:
    if getattr(args, "dsn", None):
        from . import pg_backend

        backend = pg_backend.PostgresBackend.connect(args.dsn)
        return Screener(backend, pg_backend.load_entities(backend.conn), thresholds)
    entities = _entities(args)
    return Screener(MemoryIndex(ofac.all_names(entities)), entities, thresholds)


def cmd_screen(args: argparse.Namespace) -> int:
    screener = _screener(args)
    exit_code = 0
    for name in args.names:
        result = screener.screen(name)
        if args.json:
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"{name}")
            for line in result.explain():
                print(f"  {line}")
        exit_code = max(exit_code, {"CLEAR": 0, "REVIEW": 1, "HIT": 2}[result.decision])
    return exit_code if args.exit_code else 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    screener = _screener(args)
    rows = benchmark.load_queries(split=args.split)
    start = time.perf_counter()
    scored = benchmark.score_queries(screener, rows)
    elapsed = time.perf_counter() - start
    metrics = benchmark.evaluate(scored, screener.thresholds)
    print(benchmark.format_report(args.split, metrics, screener.thresholds))
    print(f"time: {elapsed:.1f}s, {1000 * elapsed / max(len(rows), 1):.1f} ms/query")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(metrics, indent=2) + "\n")

    failures = []
    if args.min_recall is not None and metrics["recall"] < args.min_recall:
        failures.append(f"recall {metrics['recall']:.4f} < {args.min_recall}")
    if args.max_false_hit is not None and metrics["false_hit_rate"] > args.max_false_hit:
        failures.append(f"false HIT rate {metrics['false_hit_rate']:.4f} > {args.max_false_hit}")
    if args.max_review is not None and metrics["review_rate_negatives"] > args.max_review:
        failures.append(f"review rate {metrics['review_rate_negatives']:.4f} > {args.max_review}")
    for f in failures:
        print(f"QUALITY GATE FAILED: {f}", file=sys.stderr)
    return 1 if failures else 0


def cmd_tune(args: argparse.Namespace) -> int:
    # Thresholds do not affect which candidates are found or how they score,
    # so any placeholder works while collecting scores.
    screener = _screener(args, Thresholds(review=0.0, hit=1.0))
    scored = benchmark.score_queries(screener, benchmark.load_queries(split="dev"))
    t = benchmark.tune(scored, args.target_recall)
    metrics = benchmark.evaluate(scored, t)
    print(benchmark.format_report("dev (tuning split)", metrics, t))
    if args.write:
        benchmark.write_thresholds(t, metrics, args.target_recall)
        print(f"wrote {benchmark.THRESHOLDS_FILE}")
    return 0


def cmd_pg_load(args: argparse.Namespace) -> int:
    import psycopg

    from . import pg_backend

    entities = _entities(args)
    with psycopg.connect(args.dsn) as conn:
        n = pg_backend.load_list(conn, entities)
    print(f"loaded {len(entities)} entities, {n} names")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sanctions-screen", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    def list_args(sp: argparse.ArgumentParser, dsn: bool = True) -> None:
        sp.add_argument("--sdn", help="SDN.CSV(.gz); default: the committed snapshot")
        sp.add_argument("--alt", help="ALT.CSV(.gz) with aliases")
        if dsn:
            sp.add_argument("--dsn", help="use the PostgreSQL backend at this DSN")

    s = sub.add_parser("screen", help="screen one or more names")
    s.add_argument("names", nargs="+")
    s.add_argument("--json", action="store_true")
    s.add_argument(
        "--exit-code",
        action="store_true",
        help="exit 0 for CLEAR, 1 for REVIEW, 2 for HIT (worst over all names)",
    )
    list_args(s)
    s.set_defaults(func=cmd_screen)

    b = sub.add_parser("benchmark", help="evaluate on the labelled benchmark")
    b.add_argument("--split", choices=["dev", "test", "all"], default="test")
    b.add_argument("--json-out")
    b.add_argument("--min-recall", type=float)
    b.add_argument("--max-false-hit", type=float)
    b.add_argument("--max-review", type=float)
    list_args(b)
    b.set_defaults(func=cmd_benchmark)

    t = sub.add_parser("tune", help="derive thresholds from the dev split")
    t.add_argument("--target-recall", type=float, default=0.99)
    t.add_argument("--write", action="store_true", help="save to thresholds.json")
    list_args(t)
    t.set_defaults(func=cmd_tune)

    pl = sub.add_parser("pg-load", help="load the list into PostgreSQL")
    pl.add_argument("--dsn", required=True)
    list_args(pl, dsn=False)
    pl.set_defaults(func=cmd_pg_load)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
