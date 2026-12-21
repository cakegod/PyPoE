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

bash tools/ci/goose-tests.sh
