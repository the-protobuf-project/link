#!/usr/bin/env bash
# Checks the vectors of the updates capability (updates/vectors/README.md):
#   1. runs the generator (updates/vectors/tools, Go standard library only, GOPROXY=off, no download) into a temporary
#      folder and compares its three files with the committed ones byte for byte; skips with a message when Go is not on PATH;
#   2. runs crosscheck.py, which verifies every signature with the openssl command line, computes every bucket again with
#      hashlib and openssl dgst, and every CRC and reading again with zlib; skips with a message when python3 or openssl is
#      missing (OPENSSL names the openssl program, default /opt/homebrew/opt/openssl@3/bin/openssl);
#   3. prints the number of cases of each file.
# The temporary folder holds the Go build cache too and is removed on exit.
#
# Usage: check_updates_vectors.sh
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
vec="$root/updates/vectors"
files=(manifest.vec rollout.vec journal.vec)
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

for f in "${files[@]}"; do
  [ -f "$vec/$f" ] || { echo "FAIL: $vec/$f is missing" >&2; exit 1; }
done

if command -v go >/dev/null 2>&1; then
  mkdir "$tmp/out"
  (cd "$vec/tools" && GOTOOLCHAIN=local GOPROXY=off GOFLAGS=-mod=mod GOCACHE="$tmp/gocache" go run . -out "$tmp/out" >"$tmp/gen.log" 2>&1) \
    || { cat "$tmp/gen.log" >&2; echo "FAIL: the generator failed" >&2; exit 1; }
  for f in "${files[@]}"; do
    if ! cmp -s "$tmp/out/$f" "$vec/$f"; then
      echo "FAIL: $f differs from the output of the generator; first differences:" >&2
      diff "$tmp/out/$f" "$vec/$f" | head -10 | cut -c1-200 >&2 || true
      exit 1
    fi
  done
  echo "generator: manifest.vec, rollout.vec and journal.vec are the generator's output byte for byte"
else
  echo "SKIP: go is not on PATH; the generator was not run and the files were not compared with its output"
fi

openssl_bin="${OPENSSL:-/opt/homebrew/opt/openssl@3/bin/openssl}"
if command -v python3 >/dev/null 2>&1 && [ -x "$openssl_bin" ]; then
  OPENSSL="$openssl_bin" python3 -I "$vec/tools/crosscheck.py"
else
  echo "SKIP: python3 or $openssl_bin is missing; signatures, buckets and CRCs were not checked by other tools"
fi

total=0
for f in "${files[@]}"; do
  n=$(awk '!/^#/ && NF && $1 != "updatevec" && $1 != "pubkey" && $1 != "device" && $1 != "base" { n++ } END { print n + 0 }' "$vec/$f")
  [ "$n" -gt 0 ] || { echo "FAIL: $f has no case" >&2; exit 1; }
  echo "$f: $n cases"
  total=$((total + n))
done
echo "OK: ${#files[@]} files, $total cases"
