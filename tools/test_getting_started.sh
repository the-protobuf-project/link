#!/usr/bin/env bash
# Runs docs/guides/getting-started.md as it is written: takes the files out of the page, generates, builds, runs both sides and compares the output.
# Usage: tools/test_getting_started.sh RUNTIME_GO RUNTIME_CPP      (needs go, cmake, protoc, and protoc-gen-go and protoc-gen-link on the PATH)
set -eu
[ $# -eq 2 ] || { echo "usage: $0 RUNTIME_GO RUNTIME_CPP" >&2; exit 2; }
page=$(cd "$(dirname "$0")/.." && pwd)/docs/guides/getting-started.md
work=$(mktemp -d)
trap 'jobs -p | xargs kill 2>/dev/null || true; rm -rf "$work"' EXIT
ln -s "$(cd "$1" && pwd)" "$work/runtime-go"
ln -s "$(cd "$2" && pwd)" "$work/runtime-cpp"
fail() { echo "FAIL: $*" >&2; for f in "$work"/*.txt; do echo "--- $f"; cat "$f"; done >&2; exit 1; }

# block LANGUAGE TEXT: the first block of that language whose text holds TEXT
block() {
  awk -v lang="$1" -v want="$2" '
    /^```/ && !on { on = ($0 == "```" lang); if (!on) skip = !skip; if (skip) { on = 0 }; if (on) { text = "" } ; next }
    /^```/ && on { on = 0; if (index(text, want)) { printf "%s", text; found = 1; exit } next }
    on { text = text $0 "\n" }
    END { exit !found }' "$page" || { echo "no $1 block with: $2" >&2; exit 1; }
}
put() { mkdir -p "$(dirname "$work/$1")"; block "$2" "$3" > "$work/$1"; }

put lamp/proto/acme/lamp/v1/lamp.proto proto 'syntax = "proto3"'
put lamp/link.yaml yaml 'version: v1'
put lamp/device/main.go go '// lamp/device/main.go'
put lamp/app/main.go go '// lamp/app/main.go'
put lamp/go.mod text '// lamp/go.mod'
(cd "$work" && block sh 'cd lamp' > generate.sh && bash -eu generate.sh) || fail "the generation"
(cd "$work/lamp" && go mod tidy && go build -o "$work/lamp-device" ./device && go build -o "$work/lamp-app" ./app) || fail "the Go build"
"$work/lamp-device" > "$work/lamp-device.txt" &
"$work/lamp-app" > "$work/lamp-app.txt" || fail "the app of the lamp"
wait
block text 'app: level 0' | diff - "$work/lamp-app.txt" || fail "the app printed something else than the page"
block text 'lamp: brightness set' | diff - "$work/lamp-device.txt" || fail "the lamp printed something else than the page"
echo "ok: the lamp and the app in Go"

put first-message/device/device.cc cpp '// first-message/device/device.cc'
put first-message/device/CMakeLists.txt cmake '# first-message/device/CMakeLists.txt'
put first-message/app/main.go go '// first-message/app/main.go'
put first-message/app/go.mod text '// first-message/app/go.mod'
(cd "$work/first-message/device" && cmake -S . -B build > "$work/cmake.txt" 2>&1 && cmake --build build --target device >> "$work/cmake.txt" 2>&1) || fail "the C++ build"
(cd "$work/first-message/app" && go mod tidy && go build -o "$work/first-app" .) || fail "the Go build of the first message"
"$work/first-message/device/build/device" > "$work/first-device.txt" &
"$work/first-app" > "$work/first-app.txt" || fail "the app of the thermometer"
wait
block text 'app: interval set' | diff - "$work/first-app.txt" || fail "the app printed something else than the page"
block text 'device: reading 1' | diff - "$work/first-device.txt" || fail "the device printed something else than the page"
echo "ok: the device in C++ and the app in Go"
