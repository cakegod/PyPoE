#!/usr/bin/env bash
set -euo pipefail
# Tests embed their own vectors or construct inputs in Goose.
# PYPOE_DATA_DIR is PoE 1 only; PoE 2 checks use PYPOE_TEST_POE2_CLIENT.
if [[ -n ${PYPOE_DATA_DIR:-} && -z ${PYPOE_TEST_CLIENT:-} ]]; then
    export PYPOE_TEST_CLIENT="$(realpath -- "$PYPOE_DATA_DIR")"
fi
mkdir -p .cache/goose
tools/goose build goose/tests/support/arguments_cli.goose --offline -o .cache/goose/arguments
for test in goose/tests/*.goose; do
    echo "Testing $test"
    tools/goose-test verify "$test" --jobs "${GOOSE_TEST_JOBS:-2}"
done
