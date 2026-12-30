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
# Optional rows skip unless their environment is configured; mandatory suites
# still have to pass, so only allow explicit skips.
tools/goose-test --profile ci --allow-skipped
