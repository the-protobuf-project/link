#!/usr/bin/env bash
# Test of tools/bench_tables: two sample result files and a sample README (tools/testdata), run as one command.
# It checks the written README against the expected one, --check on a current and on a stale README, and that the
# script refuses files that break the rules of docs/benchmarks.md section 6 (exit code 2, with the reason).
# Needs python3 on the host. Usage: tools/test_bench_tables.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tool="$here/bench_tables"
data="$here/testdata"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail=0

run() { python3 -I -B "$tool" --issues "$data/bench_sample_issues.json" "$@"; }

expect() { # expect NAME WANTED_EXIT [STDERR_PATTERN] -- ARGS...
  local name="$1" want="$2" pat="$3"; shift 4
  local code=0
  run "$@" 2> "$work/err" || code=$?
  if [ "$code" -ne "$want" ] || { [ -n "$pat" ] && ! grep -q -- "$pat" "$work/err"; }; then
    echo "FAIL $name: exit $code (wanted $want), stderr: $(cat "$work/err")"; fail=1
  else
    echo "ok   $name"
  fi
}

# Changes entry INDEX of file IN with a Python statement on e (the entry) or d (the document); writes OUT.
mutate() { python3 -I - "$1" "$2" "$3" "$4" <<'PY'
import json, sys
src, out, idx, stmt = sys.argv[1:5]
d = json.load(open(src))
e = d["results"][int(idx)]
exec(stmt)
json.dump(d, open(out, "w"))
PY
}

host="$data/bench_sample_host.json"
mixed="$data/bench_sample_mixed.json"
cp "$data/bench_sample_readme.md" "$work/readme.md"

expect "write" 0 "" -- "$work/readme.md" "$host" "$mixed"
if diff -u "$data/bench_sample_readme.expected.md" "$work/readme.md"; then echo "ok   output equals the expected README"; else echo "FAIL output differs"; fail=1; fi
expect "check on a current README" 0 "" -- --check "$work/readme.md" "$host" "$mixed"

mutate "$host" "$work/changed.json" 0 'e["rtt_p99_us"]["median"] = 201.0'
expect "check fails when a number in the JSON changed" 1 "differs" -- --check "$work/readme.md" "$work/changed.json" "$mixed"
sed 's/| go\/cpp | echo.12 | gen | 100 /| go\/cpp | echo.12 | gen | 101 /' "$work/readme.md" > "$work/edited.md"
expect "check fails when the README was edited by hand" 1 "differs" -- --check "$work/edited.md" "$host" "$mixed"
expect "check fails with no results at all" 1 "differs" -- --check "$work/readme.md"

expect "runtime filter" 0 "" -- --runtime swift "$work/readme.md" "$host" "$mixed"
if grep -q 'swift/swift' "$work/readme.md" && ! grep -q 'go/cpp' "$work/readme.md"; then echo "ok   filter keeps only swift hosts"; else echo "FAIL filter"; fail=1; fi
cp "$data/bench_sample_readme.md" "$work/empty.md"
expect "no result file" 0 "" -- "$work/empty.md"
if grep -q 'No result file yet' "$work/empty.md" && grep -q 'link#22' "$work/empty.md" && grep -q 'no board run yet' "$work/empty.md"; then echo "ok   empty README keeps the open known issue"; else echo "FAIL empty"; fail=1; fi

mutate "$mixed" "$work/b1.json" 1 'e["transport_label"] = "host"'
expect "CAN must be labelled simulated" 2 "transport_label simulated" -- "$work/readme.md" "$host" "$work/b1.json"
mutate "$mixed" "$work/b2.json" 2 'e["fake"] = False'
expect "fake radio needs fake true" 2 "fake must be true" -- "$work/readme.md" "$work/b2.json"
mutate "$host" "$work/b3.json" 0 'e["rtt_p99_us"] = None'
expect "p50 without p99" 2 "without rtt_p99_us" -- "$work/readme.md" "$work/b3.json"
mutate "$host" "$work/b4.json" 0 'e["transport"] = "udp_wifi"; e["transport_label"] = "board"'
expect "board without delivered_by" 2 "delivered_by" -- "$work/readme.md" "$work/b4.json"
mutate "$host" "$work/b5.json" 0 'e["transport"] = "udp_wifi"; e["transport_label"] = "board"; d["run"]["delivered_by"] = "owner-1"'
expect "board on a Mac" 2 "ESP-IDF" -- "$work/readme.md" "$work/b5.json"
mutate "$mixed" "$work/b6.json" 4 'e["invalid_reason"] = None'
expect "invalid without a reason" 2 "invalid_reason" -- "$work/readme.md" "$work/b6.json"
mutate "$host" "$work/b7.json" 4 'd["software"]["baseline"] = []'
expect "baseline layer without its version" 2 "software.baseline" -- "$work/readme.md" "$work/b7.json"
sed 's/"rtt_worst_us": 3000/"rtt_worst_us": NaN/' "$host" > "$work/b8.json"
expect "NaN" 2 "not allowed" -- "$work/readme.md" "$work/b8.json"
printf 'no markers here\n' > "$work/nomark.md"
expect "README without markers" 2 "bench-tables:begin" -- "$work/nomark.md" "$host"

if [ "$fail" -ne 0 ]; then echo "test_bench_tables: FAILED"; exit 1; fi
echo "test_bench_tables: all passed"
