#!/usr/bin/env bash
# Runs log-origin.py on each case folder and compares the output with the case's expected.txt.
# Usage: run.sh [--update]   (--update rewrites expected.txt from the current output)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
SCRIPT="$HERE/../../skills/olake-develop/scripts/log-origin.py"
fail=0
for case in "$HERE"/*/; do
  name=$(basename "$case")
  got=$(cd "$case" && python3 "$SCRIPT" logs)
  if [[ ${1:-} == --update ]]; then printf '%s\n' "$got" > "$case/expected.txt"; echo "updated $name"; continue; fi
  if diff <(printf '%s\n' "$got") "$case/expected.txt" > /dev/null; then echo "ok   $name"; else echo "FAIL $name"; diff <(printf '%s\n' "$got") "$case/expected.txt"; fail=1; fi
done
exit $fail
