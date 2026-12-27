#!/usr/bin/env bash
# Fails when examples/starter/thermo.binpb, the committed FileDescriptorSet of the starter proto, is not what protoc 37.0
# writes from examples/starter/proto now. runtime-kotlin reads that file in a test (the host's hand-written Schema.kt is compared
# with it), so it must follow the proto. It is a script and not a Bazel test: it needs protoc, which neither the Bazel module of this
# repository nor the sandbox of a test has, and a test that skips without protoc would pass without checking anything.
#
# The command (run from examples/starter; the stand-ins for google/api and buf/validate are the ones the plugin tests use):
#   protoc --include_imports --descriptor_set_out=thermo.binpb -I proto -I ../../plugin/tests/common proto/acme/thermo/v1/thermo.proto
#
# Usage: check_starter_descriptor.sh           regenerate into a temporary folder and compare; exit 1 on a difference
#        check_starter_descriptor.sh --write   write examples/starter/thermo.binpb
# PROTOC names the protoc to use (default: protoc on the PATH); it must be version 37.0, as the bytes depend on it.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
protoc="${PROTOC:-protoc}"
version="$("$protoc" --version)"
[ "$version" = "libprotoc 37.0" ] || { echo "FAIL: $protoc is '$version', need 'libprotoc 37.0'" >&2; exit 2; }

committed="$root/examples/starter/thermo.binpb"
if [ "${1:-}" = "--write" ]; then
  out="$committed"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  out="$tmp/thermo.binpb"
fi

cd "$root/examples/starter"
"$protoc" --include_imports --descriptor_set_out="$out" -I proto -I ../../plugin/tests/common proto/acme/thermo/v1/thermo.proto
[ "$out" = "$committed" ] && { echo "wrote $committed"; exit 0; }

if cmp -s "$out" "$committed"; then
  echo "OK: examples/starter/thermo.binpb is what $version writes from examples/starter/proto"
else
  echo "FAIL: examples/starter/thermo.binpb differs from what $version writes from examples/starter/proto;" >&2
  echo "      run tools/check_starter_descriptor.sh --write and commit the file" >&2
  exit 1
fi
