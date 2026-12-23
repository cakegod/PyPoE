#!/usr/bin/env bash
# Compiler probes for unary minus at the i64/u64 boundary. The compiler accepts
# -2^63 into i64 and runs it; the linter must report the push loop there. The
# same source into u64 is rejected by the compiler; the linter must stay silent.
set -euo pipefail
bin=$1
goose=tools/goose
tmp=$(mktemp -d .cache/goose/unary.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT

valid_probe() {
    local label=$1 lit=$2
    local file="$tmp/$label.valid.goose"
    cat >"$file" <<EOF
fn main() {
    var out: i64[>..] = [];
    let xs = [$lit];
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
    "$goose" check "$file" --offline
    "$goose" build "$file" --offline -o "$tmp/program" >/dev/null
    [[ $("$tmp/program") == "[-9223372036854775808]" ]]
    "$goose" run "$file" --offline --debug >"$tmp/debug"
    [[ $(cat "$tmp/debug") == "[-9223372036854775808]" ]]
    local status=0
    "$bin" -A all -W push-loop-append --deny-warnings --format short "$file" >/dev/null 2>"$tmp/err" || status=$?
    [[ $status == 1 ]]
    grep -Fq 'error[push-loop-append]' "$tmp/err"
}

rejected_probe() {
    local label=$1 lit=$2
    local file="$tmp/$label.rejected.goose"
    cat >"$file" <<EOF
fn main() {
    var out: u64[>..] = [];
    let xs = [$lit];
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
    local status=0
    "$goose" check "$file" --offline >"$tmp/compiler" 2>&1 || status=$?
    [[ $status != 0 ]]
    grep -Fq 'expected a value of type u64, got i64' "$tmp/compiler"
    status=0
    "$bin" -A all -W push-loop-append --deny-warnings --format short "$file" >/dev/null 2>"$tmp/err" || status=$?
    [[ $status == 0 && ! -s "$tmp/err" ]]
}

valid_probe decimal -9223372036854775808
valid_probe hex -0x8000000000000000
rejected_probe decimal -9223372036854775808
rejected_probe hex -0x8000000000000000
echo "unary_minus_probe: i64 accepted and reported; u64 rejected and silent"
