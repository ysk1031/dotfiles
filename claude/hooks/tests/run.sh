#!/bin/bash
# Run every hook test, and name the hooks that have none.
# Usage: claude/hooks/tests/run.sh
set -uo pipefail

tests=$(cd "$(dirname "$0")" && pwd)
hooks=$(dirname "$tests")
# These only inject fixed text, so there is no verdict to test.
untested_ok='decision-review-reminder trigger-check-reminder'

failed=0
for t in "$tests"/*.test.py; do
  name=$(basename "$t" .test.py)
  if out=$(python3 -I "$t" 2>&1); then
    printf 'ok    %-24s %s\n' "$name" "$(tail -1 <<<"$out")"
  else
    printf 'FAIL  %s\n%s\n' "$name" "$out"
    failed=1
  fi
done

for h in "$hooks"/*.sh "$hooks"/*.py; do
  name=$(basename "${h%.*}")
  [[ -f $tests/$name.test.py ]] && continue
  [[ " $untested_ok " == *" $name "* ]] && continue
  printf 'NOTEST %s\n' "$name"
  failed=1
done
exit $failed
