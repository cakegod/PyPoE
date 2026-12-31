#!/usr/bin/env bash
# Blood CI gate: mirrors the Goose CI entry points for the Blood port.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd -P)
cd "$root"

step=${1:-all}
case "$step" in
    check|test|lint|build|parity|mapping|all) ;;
    *)
        printf 'usage: tools/blood/ci.sh [check|test|lint|build|parity|mapping|all]\n' >&2
        exit 2
        ;;
esac

run_check() {
    (cd blood && ../tools/blood/blood check --all-errors)
}
run_test() {
    (cd blood && ../tools/blood/blood test)
}
run_lint() {
    (cd blood && ../tools/blood/blood lint)
}
run_build() {
    (cd blood && ../tools/blood/blood build --release)
}
run_parity() {
    python3 tools/blood/mapping.py --check
    python3 tools/blood/parity.py
    if [[ -x tools/goose-toolchain/goose && -x .cache/goose/pypoe ]]; then
        python3 tools/blood/compare-goose.py
    else
        printf 'SKIP compare-goose: run tools/goose-toolchain/setup-toolchain.sh and build .cache/goose/pypoe first\n'
    fi
}
run_mapping() {
    python3 tools/blood/mapping.py --check
}

case "$step" in
    check) run_check ;;
    test) run_test ;;
    lint) run_lint ;;
    build) run_build ;;
    parity) run_parity ;;
    mapping) run_mapping ;;
    all)
        run_check
        run_test
        run_lint
        run_build
        run_mapping
        python3 tools/blood/parity.py
        ;;
esac
