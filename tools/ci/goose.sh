#!/usr/bin/env bash
set -euo pipefail
tools/goose format --check goose
for test in goose/tests/*.goose; do
    tools/goose check "$test"
    tools/goose run --debug "$test"
    exe=".cache/goose/$(basename "$test" .goose)"
    tools/goose build "$test" -o "$exe"
    "$exe"
done
