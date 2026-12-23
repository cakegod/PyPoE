#!/usr/bin/env bash
# Compile and run push-loop and append forms for every covered destination
# kind, in debug and native mode, and compare stdout bytes exactly.
set -euo pipefail
goose=tools/goose
tmp=$(mktemp -d .cache/goose/pushloop.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
run_kind() {
    local label=$1 type=$2
    local before="$tmp/$label.before.goose"
    local after="$tmp/$label.after.goose"
    cat >"$before" <<EOF
fn main() {
    var out: $type = [];
    let xs = [1, 2, 3];
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
    cat >"$after" <<EOF
fn main() {
    var out: $type = [];
    let xs = [1, 2, 3];
    out.append(xs);
    print(out);
}
EOF
    for side in before after; do
        local file="$tmp/$label.$side.goose"
        "$goose" check "$file" --offline
        "$goose" build "$file" --offline -o "$tmp/program" >/dev/null
        "$tmp/program" >"$tmp/$label.$side.native"
        "$goose" run "$file" --offline --debug >"$tmp/$label.$side.debug"
        cmp "$tmp/$label.$side.native" "$tmp/$label.$side.debug"
    done
    [[ -s "$tmp/$label.before.native" ]]
    cmp "$tmp/$label.before.native" "$tmp/$label.after.native"
}
run_kind grow "i64[>..]"
run_kind growshrink "i64[>..<]"
