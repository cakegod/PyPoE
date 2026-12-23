#!/usr/bin/env bash
# Measure cold/warm native builds and row-vs-function parallelism (m5/m6).
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
cd "$here"
GOOSE_BIN=${GOOSE_BIN:-"$("$here/../../goose" compiler-path)"}
export GOOSE_BIN
now() { date +%s%3N; }
measure() {
    local label=$1; shift
    local start end
    start=$(now)
    "$@" >/dev/null
    end=$(now)
    printf '%-28s %s ms\n' "$label" "$((end - start))"
}
build_dir() {
    local suite=$1 backend=$2 hash
    hash=$(printf '%s' "$suite/$backend" | sha256sum)
    printf '.cache/goose/gt-%s' "${hash%% *}"
}
suite=tests/feedback/counts.goose
rm -rf "$(build_dir "$suite" parallel)"
measure "cold native build+run" ./goose-test run "$suite" --native --jobs 2 --quiet
measure "warm native run 1" ./goose-test run "$suite" --native --jobs 2 --quiet
measure "warm native run 2" ./goose-test run "$suite" --native --jobs 2 --quiet
measure "warm native run 3" ./goose-test run "$suite" --native --jobs 2 --quiet
./goose-test run bench/rows.goose --native --jobs 4 --quiet >/dev/null
measure "4 rows, 1 function --jobs 4" ./goose-test run bench/rows.goose --native --jobs 4 --quiet
./goose-test run bench/split.goose --native --jobs 4 --quiet >/dev/null
measure "4 functions, --jobs 4" ./goose-test run bench/split.goose --native --jobs 4 --quiet
measure "4 functions, --jobs 1" ./goose-test run bench/split.goose --native --jobs 1 --quiet
