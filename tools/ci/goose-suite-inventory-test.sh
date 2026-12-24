#!/usr/bin/env bash
# Focused smoke test for suite layout changes. No game cache or suite execution.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
export GOOSE_WRAPPER="$repo/tools/goose"
mkdir -p "$repo/.cache/goose/tmp"
scratch=$(mktemp -d "$repo/.cache/goose/tmp/suite-layout.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
mkdir -p .cache goose/items/tests/fixtures/nested/tests goose/tests
ln -s "$repo/.cache/goose" .cache/goose
printf 'path=goose/tests\npath=goose/items/tests\n' > goose-test.conf
echo 'fn test_old(t: Test&) {}' > goose/tests/original.goose
echo 'fn test_item(t: Test&) {}' > goose/items/tests/item.goose
echo 'fn test_should_not_run() {}' > goose/items/tests/fixtures/nested/tests/sample.goose
inventory() { bash "$repo/tools/ci/goose-suite-inventory.sh"; }
expect_failure() {
    if inventory > out 2> error; then echo 'Expected suite inventory failure' >&2; exit 1; fi
    grep -Fq "$1" error
}
inventory > out
printf '%s\n' goose/items/tests/item.goose goose/tests/original.goose > expected
cmp expected out
mkdir -p goose/maps/tests
cp goose/items/tests/item.goose goose/maps/tests/map.goose
expect_failure 'register path=goose/maps/tests'
echo 'path=goose/maps/tests' >> goose-test.conf
# A comment or string mentioning test_ is not an executable test.
echo '// fn test_not_real() {}' > goose/maps/tests/map.goose
expect_failure 'no top-level test function in goose/maps/tests/map.goose'
mv goose/maps/tests/map.goose goose/maps/tests/item.goose
expect_failure 'duplicate suite name:'
