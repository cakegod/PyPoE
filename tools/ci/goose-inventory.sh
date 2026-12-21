#!/usr/bin/env bash
set -euo pipefail
mkdir -p .cache/goose/tmp
export TMPDIR="$PWD/.cache/goose/tmp"
unset PYPOE_DATA_DIR
.venv/bin/python -m pytest -p tests._migration --collect-only -q -m '' --poe-version generated tests >.cache/goose/collection.log || {
    tail -40 .cache/goose/collection.log
    exit 1
}
tail -1 .cache/goose/inventory.md
diff -u docs/plans/goose-tests.md .cache/goose/inventory.md
