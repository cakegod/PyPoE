#!/usr/bin/env bash
set -euo pipefail
# make test generates all embedded fixtures and checks each program first.
run_test() {
    if [[ $test == goose/tests/tables.goose ]]; then
        local -a table=(.cache/goose/pypoe --offline table export --quiet --game 1
            --data-dir tests/fixtures/minimal_data ItemClasses --objects --record-length)
        "${table[@]}" | "$@"
        "${table[@]}" --compact | "$@" --compact
    elif [[ $test == goose/tests/unique.goose ]]; then
        .cache/goose/pypoe --offline unique export Widowhail | "$@"
    else
        "$@"
    fi
}

for test in goose/tests/*.goose; do
    echo "Testing $test"
    run_test tools/goose run --offline --debug "$test" --
    exe=".cache/goose/$(basename "$test" .goose)"
    tools/goose build "$test" --offline -o "$exe"
    run_test "$exe"
done
