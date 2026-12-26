#!/bin/sh
# Fails when a source or test file (not a golden or a fixture proto) has more than 200 lines.
cd "$(dirname "$0")" || exit 1
bad=0
for f in $(find src tests -type f \( -name '*.rs' -o -name '*.c' -o -name '*.cc' -o -name '*.h' \) | grep -v '^tests/cases/'); do
  n=$(wc -l < "$f")
  if [ "$n" -gt 200 ]; then echo "$f: $n lines"; bad=1; fi
done
[ "$bad" = 0 ] && echo "line count ok (max 200)"
exit $bad
