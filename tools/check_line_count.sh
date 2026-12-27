#!/usr/bin/env bash
# Fails when a hand-written source, Starlark, shell or workflow file has more
# than LIMIT lines (default 200). Markdown, data, LICENSE and lock files are
# not checked.
#
# Exempt, and nothing else: any path under plugin/tests/cases/*/golden/ (the files
# that protoc-gen-link wrote, compared byte for byte by the plugin tests, so they
# are generated and not hand-written; a .service.c file has 200 to 420 lines) and
# plugin/target (the build output of cargo). Copies of generated files in the
# runtimes are checked by the own scripts of those repositories.
#
# Usage: check_line_count.sh [--limit=N] [FILE...]
# Without FILE it scans the repository that holds this script (for CI).
set -euo pipefail

limit=200
files=()
for arg in "$@"; do
  case "$arg" in
    --limit=*) limit="${arg#--limit=}" ;;
    *) files+=("$arg") ;;
  esac
done

if [ "${#files[@]}" -eq 0 ]; then
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  cd "$root"
  while IFS= read -r f; do files+=("$f"); done < <(
    find . \( -name .git -o -name 'bazel-*' -o -name node_modules -o -path ./plugin/target \
      -o -path './plugin/tests/cases/*/golden' \) -prune -o \
      -type f \( -name '*.sh' -o -name '*.bzl' -o -name '*.bazel' \
        -o -name '*.yml' -o -name '*.yaml' -o -name '*.go' -o -name '*.c' \
        -o -name '*.h' -o -name '*.cc' -o -name '*.cpp' -o -name '*.rs' \
        -o -name '*.kt' -o -name '*.java' -o -name '*.py' \
        -o -name '*.proto' -o -name '*.toml' -o -name '*.hpp' \
        -o -name '*.kts' -o -name '*.cmake' -o -name CMakeLists.txt \) -print | sort
  )
fi

status=0
for f in "${files[@]}"; do
  case "$f" in
    *.lock | */plugin/tests/cases/*/golden/* | plugin/tests/cases/*/golden/* | */plugin/target/* | plugin/target/*) continue ;;
  esac
  n="$(awk 'END { print NR }' "$f")"
  if [ "$n" -gt "$limit" ]; then
    echo "FAIL: $f has $n lines (limit $limit)" >&2
    status=1
  fi
done
[ "$status" -eq 0 ] && echo "OK: ${#files[@]} files, none over $limit lines"
exit "$status"
