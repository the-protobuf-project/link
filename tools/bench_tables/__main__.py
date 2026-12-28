"""Writes the benchmark tables of a README from result JSON files, or checks that they are current.

Usage: python3 -I tools/bench_tables [--check] [--runtime NAME[,NAME]] [--issues FILE] README.md RESULT.json...
Exit codes: 0 done or current, 1 --check found a difference, 2 usage or a refused file (docs/benchmarks-format.md, section 5).
"""
import argparse
import os
import sys

from bt_load import BadFile, load_issues, load_result
from bt_readme import splice
from bt_render import render


def main(argv):
    """Runs the script and returns its exit code."""
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(prog="bench_tables", description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when the README differs from the JSON")
    ap.add_argument("--runtime", help="keep only entries whose host runtime is one of these, comma separated")
    ap.add_argument("--issues", default=os.path.join(here, "..", "..", "bench", "known_issues.json"))
    ap.add_argument("readme")
    ap.add_argument("results", nargs="*")
    args = ap.parse_args(argv)
    try:
        docs = [load_result(p) for p in args.results]
        issues = load_issues(args.issues)
        with open(args.readme, encoding="utf-8") as f:
            old = f.read()
        new = splice(old, render(docs, issues, args.runtime.split(",") if args.runtime else None))
    except (BadFile, OSError) as err:
        print("bench_tables: " + str(err), file=sys.stderr)
        return 2
    if args.check:
        if new != old:
            print("bench_tables: the README differs from the JSON; run without --check", file=sys.stderr)
            return 1
        return 0
    with open(args.readme, "w", encoding="utf-8") as f:
        f.write(new)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
