#!/usr/bin/env bash
set -euo pipefail
run_test() {
    if [[ $test == goose/tests/tables.goose ]]; then
        .cache/goose/pypoe --offline table export --quiet --game 1 \
            --data-dir tests/fixtures/minimal_data ItemClasses --objects --record-length | "$@"
    elif [[ $test == goose/tests/unique.goose ]]; then
        .cache/goose/pypoe --offline unique export Widowhail | "$@"
    else
        "$@"
    fi
}

for test in goose/tests/*.goose; do
    echo "Testing $test"
    tools/goose check "$test" --offline
    run_test tools/goose run --offline --debug "$test"
    exe=".cache/goose/$(basename "$test" .goose)"
    tools/goose build "$test" --offline -o "$exe"
    run_test "$exe"
done
