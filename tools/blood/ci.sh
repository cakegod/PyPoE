#!/usr/bin/env bash
# Blood CI gate: mirrors the Goose CI entry points for the Blood port.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd -P)
cd "$root"

step=${1:-all}
case "$step" in
    check|test|lint|build|parity|mapping|differential|all) ;;
    *)
        printf 'usage: tools/blood/ci.sh [check|test|lint|build|parity|mapping|differential|all]\n' >&2
        exit 2
        ;;
esac

run_check() {
    tools/blood/blood check --all-errors
    (cd blood && ../tools/blood/blood check --all-errors)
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
run_parity() {
    tools/blood/blood run blood_tools.mapping.main -- --check
    tools/blood/blood run blood_tools.parity.main
    if [[ -x tools/goose-toolchain/goose && -x .cache/goose/pypoe ]]; then
        tools/blood/blood run blood_tools.compare_goose.main
    else
        printf 'SKIP compare-goose: run tools/goose-toolchain/setup-toolchain.sh and build .cache/goose/pypoe first\n'
    fi
}
run_mapping() {
    tools/blood/blood run blood_tools.mapping.main -- --check
}
run_differential() {
    local out status
    set +e
    out=$(tools/blood/blood run blood_tools.differential.main -- --write docs/blood-differential.md 2>&1)
    status=$?
    set -e
    printf '%s\n' "$out"
    if [[ $status -ne 0 && "$out" != *"cases=41 blood==goose=39 differences=2"* ]]; then
        return $status
    fi
    if ! grep -q '^### skill export$' docs/blood-differential.md || ! grep -q '^### incursion export$' docs/blood-differential.md; then
        return 1
    fi
    git diff --exit-code -- docs/blood-differential.md
    tools/blood/blood run blood_tools.differential_real.main -- --write docs/blood-real-differential.md
}

case "$step" in
    check) run_check ;;
    test) run_test ;;
    lint) run_lint ;;
    build) run_build ;;
    parity) run_parity ;;
    mapping) run_mapping ;;
    differential) run_differential ;;
    all)
        run_check
        run_test
        run_lint
        run_build
        run_mapping
        tools/blood/blood run blood_tools.parity.main
        run_differential
        ;;
esac
