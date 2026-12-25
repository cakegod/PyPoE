#!/usr/bin/env bash
set -euo pipefail
# Tests embed their own vectors or construct inputs in Goose.
# PYPOE_DATA_DIR is PoE 1 only; PoE 2 checks use PYPOE_TEST_POE2_CLIENT.
if [[ -n ${PYPOE_DATA_DIR:-} && -z ${PYPOE_TEST_CLIENT:-} ]]; then
    export PYPOE_TEST_CLIENT="$(realpath -- "$PYPOE_DATA_DIR")"
fi
mkdir -p .cache/goose
bash tools/ci/goose-link-fallback-test.sh
bash tools/ci/goose-download.sh
bash tools/ci/goose-knowledge.sh
tools/goose build goose/tests/support/arguments_cli.goose --offline -o .cache/goose/arguments
# Every current suite has mandatory cases, including those with optional rows.
# Never accept a whole suite silently losing coverage.
bash tools/ci/goose-suite-inventory-test.sh
suite_paths=$(tools/goose-test suites)
mapfile -t suites <<< "$suite_paths"
tools/goose-test verify-many "${suites[@]}" --jobs "${GOOSE_TEST_JOBS:-2}" \
    --suite-jobs "${GOOSE_TEST_SUITE_JOBS:-1}" \
    --json .cache/goose/tests.jsonl --junit .cache/goose/tests.xml
