#!/usr/bin/env bash
# Run from the repository root with the candidate executable as the only argument.
set -euo pipefail
candidate=${1:?provide the candidate CLI path}
mkdir -p .cache/goose
work=$(mktemp -d "$PWD/.cache/goose/parity.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
export HOME="$work" XDG_CONFIG_HOME="$work/config" XDG_CACHE_HOME="$work/cache" TMPDIR="$work" NO_COLOR=1

compare() {
    local expected=$1 reference=0 actual=0
    shift
    printf 'Checking'; printf ' %q' "$@"; echo
    .venv/bin/python -m pypoe --offline "$@" >"$work/ref.out" 2>"$work/ref.err" || reference=$?
    "$candidate" --offline "$@" >"$work/new.out" 2>"$work/new.err" || actual=$?
    if [[ $reference != "$expected" || $actual != "$expected" ]]; then
        echo "Expected exit $expected; Python: $reference, candidate: $actual" >&2
        cat "$work/ref.err" "$work/new.err" >&2
        exit 1
    fi
    diff -u "$work/ref.out" "$work/new.out"
    diff -u "$work/ref.err" "$work/new.err"
}

compare 0 unique find hail
compare 0 unique find vowofnoama
compare 0 unique find ''
compare 0 unique find no-such-item-999
compare 1 unique find hail --unique-snapshot "$work/missing.json"
