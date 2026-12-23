#!/usr/bin/env bash
# Use the actual compiler for examples, not just the linter's own lexer.
set -euo pipefail
bin=$1
tmp=$(mktemp -d .cache/goose/compiler.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
compile() {
    tools/goose check "$1" --offline
    tools/goose build "$1" --offline -o "$tmp/program" >/dev/null
}
for file in tests/cases/*.goose; do
    compile "$file"
    "$tmp/program" >"$tmp/output"
    tools/goose run "$file" --offline --debug >"$tmp/debug"
    cmp "$tmp/debug" "$tmp/output"
    "$bin" --deny-warnings "$file"
done
# Every example is a complete function body. Compare the output of the two
# executables for equivalent rewrites. A bounds violation must trap instead.
"$bin" --list >"$tmp/list"
while read -r rule rest; do
    "$bin" --explain "$rule" >"$tmp/explanation"
    for side in Before Instead; do
        file="$tmp/$side.goose"
        body=$(sed -n "/^$side:$/ { n; p; }" "$tmp/explanation")
        [[ -n $body ]]
        printf "fn main() {\n%s\n}\n" "$body" >"$file"
        compile "$file"
        trap_text=
        if [[ $side == Before ]]; then
            case $rule in
                index-len|negative-index) trap_text='out of bounds' ;;
                reversed-slice|negative-slice) trap_text='slice bounds' ;;
            esac
        fi
        if [[ -n $trap_text ]]; then
            if "$tmp/program" >"$tmp/trap" 2>&1; then exit 1; fi
            grep -q "$trap_text" "$tmp/trap"
            if tools/goose run "$file" --offline --debug >"$tmp/trap" 2>&1; then exit 1; fi
            grep -q "$trap_text" "$tmp/trap"
        else
            "$tmp/program" >"$tmp/$side.out"
            tools/goose run "$file" --offline --debug >"$tmp/debug"
            cmp "$tmp/debug" "$tmp/$side.out"
        fi
    done
    if [[ $rule == index-len ]]; then
        [[ $(cat "$tmp/Instead.out") == 2 ]]
    elif [[ $rule == negative-index || $rule == reversed-slice || $rule == negative-slice ]]; then
        [[ -s "$tmp/Instead.out" ]]
    else
        [[ -s "$tmp/Before.out" ]]
        cmp "$tmp/Before.out" "$tmp/Instead.out"
    fi
done <"$tmp/list"
