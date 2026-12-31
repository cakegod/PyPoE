#!/usr/bin/env bash
# Run the full Blood check set from the blood package.
# Usage: tools/blood/check.sh [check|test|lint|build ...]
set -uo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd -P)
cd "$root/blood" || exit 2
blood="$root/tools/blood/blood"

if [[ $# -gt 0 ]]; then
    "$blood" "$@"
    exit $?
fi

status=0
for step in "check" "test" "lint" "build --release"; do
    echo "== blood $step"
    # shellcheck disable=SC2086
    if ! "$blood" $step; then
        echo "FAILED: blood $step"
        status=1
    fi
done
exit "$status"
