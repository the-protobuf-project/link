#!/usr/bin/env bash
# Fails when updates/updates.binpb, the committed FileDescriptorSet of the updates protos, is not what protoc 37.0 writes from
# updates/proto now. It is the same kind of file as examples/starter/thermo.binpb (tools/check_starter_descriptor.sh says why it is a
# script and not a Bazel test).
#
# The command (run from updates; the stand-ins for google/api and buf/validate are the ones the plugin tests use):
#   protoc --include_imports --descriptor_set_out=updates.binpb -I proto -I ../plugin/tests/common proto/tpp/updates/v1/*.proto
#
# Usage: check_updates_descriptor.sh           regenerate into a temporary folder and compare; exit 1 on a difference
#        check_updates_descriptor.sh --write   write updates/updates.binpb
# PROTOC names the protoc to use (default: protoc on the PATH); it must be version 37.0, as the bytes depend on it.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
protoc="${PROTOC:-protoc}"
version="$("$protoc" --version)"
[ "$version" = "libprotoc 37.0" ] || { echo "FAIL: $protoc is '$version', need 'libprotoc 37.0'" >&2; exit 2; }

committed="$root/updates/updates.binpb"
if [ "${1:-}" = "--write" ]; then
  out="$committed"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  out="$tmp/updates.binpb"
fi

cd "$root/updates"
"$protoc" --include_imports --descriptor_set_out="$out" -I proto -I ../plugin/tests/common proto/tpp/updates/v1/*.proto
[ "$out" = "$committed" ] && { echo "wrote $committed"; exit 0; }

if cmp -s "$out" "$committed"; then
  echo "OK: updates/updates.binpb is what $version writes from updates/proto"
else
  echo "FAIL: updates/updates.binpb differs from what $version writes from updates/proto;" >&2
  echo "      run tools/check_updates_descriptor.sh --write and commit the file" >&2
  exit 1
fi
