#!/usr/bin/env bash
set -euo pipefail
make test
bash tools/ci/goose-package.sh
tools/goose run goose/main.goose --offline --debug -- --offline unique find hail \
    | diff -u <(printf 'Spinehail\nWidowhail\n') -
