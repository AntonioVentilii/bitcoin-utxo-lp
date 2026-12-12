#!/usr/bin/env bash
set -euo pipefail

MAX_LINES=300

# A file over MAX_LINES today has its own cap, its line count today. A cap only goes
# down, and its line goes once the file is under MAX_LINES. Never raise one: split the
# file instead.
cap_for() {
  case "$1" in
    simulation/coinselection.py) echo 690 ;;
    tests/test_optimality_exhaustive.py) echo 463 ;;
    simulation/simulator.py) echo 459 ;;
    tests/test_simulation_coinselection.py) echo 363 ;;
    tests/test_unit_simple_model.py) echo 343 ;;
    src/bitcoin_utxo_lp/model.py) echo 304 ;;
    *) echo "$MAX_LINES" ;;
  esac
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
exit $status
