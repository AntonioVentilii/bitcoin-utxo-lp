#!/usr/bin/env bash
set -euo pipefail

MAX_LINES=300

# A file over MAX_LINES today has its own cap, its line count today. A cap only goes
# down: the pull request that shortens the file lowers it to the new count, and removes
# it once the file is within MAX_LINES. Never raise one: split the file instead.
CAPS="
simulation/coinselection.py 690
tests/test_optimality_exhaustive.py 463
simulation/simulator.py 459
tests/test_simulation_coinselection.py 363
tests/test_unit_simple_model.py 343
src/bitcoin_utxo_lp/model.py 304
"

cap_for() {
  awk -v file="$1" -v fallback="$MAX_LINES" \
    '$1 == file { cap = $2 } END { print (cap ? cap : fallback) }' <<< "$CAPS"
}

status=0
while IFS= read -r f; do
  lines=$(( $(wc -l < "$f") ))
  cap=$(cap_for "$f")
  if [ "$lines" -gt "$cap" ]; then
    echo "$f has $lines lines, over its limit of $cap"
    status=1
  fi
done < <(git ls-files '*.py')

while read -r f cap; do
  [ -z "$f" ] && continue
  if [ ! -f "$f" ]; then
    echo "$f has a cap but no longer exists: remove its cap"
    status=1
    continue
  fi
  lines=$(( $(wc -l < "$f") ))
  if [ "$lines" -le "$MAX_LINES" ]; then
    echo "$f has $lines lines, within $MAX_LINES: remove its cap"
    status=1
  elif [ "$lines" -lt "$cap" ]; then
    echo "$f has $lines lines, under its cap of $cap: lower the cap to $lines"
    status=1
  fi
done <<< "$CAPS"
exit $status
