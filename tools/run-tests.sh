#!/usr/bin/env bash
# Runs the offline test suites (no Factorio needed). Live checks against a real game are in
# tools/live/live_check.py.
set -uo pipefail
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
py=${PYTHON:-$repo/.venv/bin/python}
cd "$repo"

suites=(
  "tests/test_bridge.py"
  "tests/test_bridge.py --binary"
  "tests/test_binary.py"
  "tests/test_data_stage.py"
  "tests/test_events.py"
  "tests/test_fuzz.py"
  "tools/mock_server/test_mock_server.py"
  "tools/mock_server/test_mock_fuzz.py"
)

failed=0
for suite in "${suites[@]}"; do
  start=$SECONDS
  # shellcheck disable=SC2086
  if out=$("$py" $suite 2>&1); then
    status=pass
  else
    status=FAIL
    failed=$((failed + 1))
  fi
  printf '%-4s %4ss  %-42s %s\n' "$status" $((SECONDS - start)) "$suite" "$(tail -n 1 <<<"$out" | cut -c1-80)"
  [[ $status == FAIL ]] && tail -n 20 <<<"$out" | sed 's/^/     | /'
done
exit $((failed > 0))
