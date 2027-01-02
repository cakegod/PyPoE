#!/usr/bin/env bash
# Blood CI gate for the native Blood repository.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd -P)
cd "$root"

step=${1:-all}
case "$step" in
    check|schema|test|lint|build|golden|parity|all) ;; 
    *)
        printf 'usage: tools/blood/ci.sh [check|schema|test|lint|build|golden|parity|all]\n' >&2
        exit 2
        ;;
esac

run_check() {
    tools/blood/blood check --all-errors
    tools/blood/schema-check
    (cd blood && ../tools/blood/blood check --all-errors)
}
run_schema() {
    tools/blood/schema-check
}
run_test() {
    (cd blood && ../tools/blood/blood test)
}
run_lint() {
    tools/blood/blood lint
    (cd blood && ../tools/blood/blood lint)
}
run_build() {
    (cd blood && ../tools/blood/blood build --release)
}
run_golden() {
    tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood
}

case "$step" in
    check) run_check ;;
    schema) run_schema ;;
    test) run_test ;;
    lint) run_lint ;;
    build) run_build ;;
    golden|parity) run_golden ;;
    all)
        run_check
        run_schema
        run_test
        run_lint
        run_build
        run_golden
        ;;
esac
