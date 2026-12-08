#!/usr/bin/env bash
#
# Run every offline unittest suite: scripts/tests plus each skills/*/tests.
# No network, no browser, no third-party packages needed.
#
# Usage:
#   bash scripts/run-unit-tests.sh
#
# Exit code: 0 if every suite passes, 1 if any suite fails.

set -uo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

failed=()
for dir in scripts/tests skills/*/tests; do
  [ -d "$dir" ] || continue
  echo "=== $dir ==="
  if ! python3 -m unittest discover -s "$dir"; then
    failed+=("$dir")
  fi
done

if [ "${#failed[@]}" -gt 0 ]; then
  echo "FAILED suites: ${failed[*]}" >&2
  exit 1
fi
echo "All unit test suites passed."
