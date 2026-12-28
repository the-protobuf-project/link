#!/usr/bin/env bash
# Checks the Noise test vectors of Link's handshake (vectors/noise/, spec 10.1): each JSON file is valid, holds at least
# one entry, every entry has the protocol name Noise_NNpsk0_25519_ChaChaPoly_SHA256 in its file name, and its SHA-256
# is the one in SHA256SUMS next to it. The files are data from another project and must not be edited.
#
# Usage: check_noise_vectors.sh [FILE...]   (without FILE: every vectors/noise/*.json of this repository)
set -euo pipefail

files=("$@")
if [ "${#files[@]}" -eq 0 ]; then
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  while IFS= read -r f; do files+=("$f"); done < <(find "$root/vectors/noise" -name '*.json' | sort)
fi
[ "${#files[@]}" -gt 0 ] || { echo "FAIL: no Noise vector file found" >&2; exit 1; }

sha() { if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }

bad=0
for f in "${files[@]}"; do
  name="$(basename "$f")"
  want="$(awk -v n="$name" '$2 == n { print $1 }' "$(dirname "$f")/SHA256SUMS")"
  if [ -z "$want" ]; then echo "$f: not in SHA256SUMS" >&2; bad=1; continue; fi
  if [ "$(sha "$f")" != "$want" ]; then echo "$f: SHA-256 differs from SHA256SUMS (the file is data and must not be edited)" >&2; bad=1; continue; fi
  proto="Noise_$(echo "$name" | sed -e 's/^cacophony-//' -e 's/\.json$//')"
  n="$(jq --arg p "$proto" '[.vectors[] | select(.protocol_name == $p)] | length' "$f")"
  total="$(jq '.vectors | length' "$f")"
  if [ "$n" -lt 1 ] || [ "$n" -ne "$total" ]; then echo "$f: $n of $total entries have the protocol name $proto" >&2; bad=1; continue; fi
  echo "$f: $n entries, $proto"
done
[ "$bad" -eq 0 ] || { echo "FAIL: Noise vectors" >&2; exit 1; }
echo "OK: ${#files[@]} Noise files"
