#!/usr/bin/env bash
set -euo pipefail
# Tests embed their own vectors or construct inputs in Goose.
run_test() {
    if [[ $test == goose/tests/arguments.goose ]]; then
        "$@"
        if [[ -n ${PYPOE_DATA_DIR:-} ]]; then bash tools/ci/goose-cli-tests.sh "$@" --modifiers; fi
    elif grep -q "^import runner from" "$test"; then
        bash tools/ci/goose-cli-tests.sh "$@"
    elif [[ $test == goose/tests/tables.goose ]]; then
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
    if grep -q '^import testing from' "$test"; then
        tools/goose-test verify "$test" --jobs "${GOOSE_TEST_JOBS:-2}"
        continue
    fi
    run_test tools/goose run --offline --debug "$test" --
    exe=".cache/goose/$(basename "$test" .goose)"
    tools/goose build "$test" --offline -o "$exe"
    run_test "$exe"
done
