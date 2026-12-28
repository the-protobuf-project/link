#!/usr/bin/env bash
# Fails when examples/bench/bench.binpb, the committed FileDescriptorSet of the bench proto, is not what protoc 37.0
# writes from examples/bench/proto now. The benchmark programs of the runtimes may read that file, so it must follow the proto. It is a
# script and not a Bazel test: it needs protoc, which neither the Bazel module of this repository nor the sandbox of a test has, and a
# test that skips without protoc would pass without checking anything.
#
# The command (run from examples/bench; the stand-ins for google/api and buf/validate are the ones the plugin tests use):
#   protoc --include_imports --descriptor_set_out=bench.binpb -I proto -I ../../plugin/tests/common proto/tpp/bench/v1/bench.proto
#
# Usage: check_bench_descriptor.sh           regenerate into a temporary folder and compare; exit 1 on a difference
#        check_bench_descriptor.sh --write   write examples/bench/bench.binpb
# PROTOC names the protoc to use (default: protoc on the PATH); it must be version 37.0, as the bytes depend on it.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
protoc="${PROTOC:-protoc}"
version="$("$protoc" --version)"
[ "$version" = "libprotoc 37.0" ] || { echo "FAIL: $protoc is '$version', need 'libprotoc 37.0'" >&2; exit 2; }

committed="$root/examples/bench/bench.binpb"
if [ "${1:-}" = "--write" ]; then
  out="$committed"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  out="$tmp/bench.binpb"
fi

cd "$root/examples/bench"
"$protoc" --include_imports --descriptor_set_out="$out" -I proto -I ../../plugin/tests/common proto/tpp/bench/v1/bench.proto
[ "$out" = "$committed" ] && { echo "wrote $committed"; exit 0; }

if cmp -s "$out" "$committed"; then
  echo "OK: examples/bench/bench.binpb is what $version writes from examples/bench/proto"
else
  echo "FAIL: examples/bench/bench.binpb differs from what $version writes from examples/bench/proto;" >&2
  echo "      run tools/check_bench_descriptor.sh --write and commit the file" >&2
  exit 1
fi
