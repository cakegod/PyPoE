#!/usr/bin/env bash
set -euo pipefail
bash tools/ci/goose-schema.sh
bash tools/ci/goose-codec.sh
bash tools/ci/goose-parquet.sh
tools/goose format --check goose
tools/goose check goose/main.goose --offline
tools/goose run goose/main.goose --offline --debug -- --offline unique find hail \
    | diff -u <(printf 'Spinehail\nWidowhail\n') -
tools/goose build goose/main.goose --offline -o .cache/goose/pypoe

run_test() {
    if [[ $test == goose/tests/tables.goose ]]; then
        .cache/goose/pypoe --offline table export --quiet --game 1 \
            --data-dir tests/fixtures/minimal_data ItemClasses --objects --record-length | "$@"
    else
        "$@"
    fi
}

for test in goose/tests/*.goose; do
    tools/goose check "$test"
    run_test tools/goose run --debug "$test"
    exe=".cache/goose/$(basename "$test" .goose)"
    tools/goose build "$test" -o "$exe"
    run_test "$exe"
done
