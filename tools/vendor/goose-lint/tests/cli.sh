#!/usr/bin/env bash
set -euo pipefail
bin=$1
tmp=$(mktemp -d .cache/goose/test.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/src" "$tmp/.cache" "$tmp/build"
ln -s .. "$tmp/src/back"
ln -s 'a b.goose' "$tmp/src/link.goose"
loop='for i in 0..items.len { print(i); }'
printf 'fn main() {\n    let items = [1];\n    %s\n}\n' "$loop" > "$tmp/src/a b.goose"
for f in .cache/x.goose build/x.goose ignored.txt; do cp "$tmp/src/a b.goose" "$tmp/$f"; done
"$bin" --format short "$tmp" 2>"$tmp/log"
[[ $(wc -l <"$tmp/log") == 1 ]]
grep -Fq "$tmp/src/a b.goose:3:5: warning[counted-loop]" "$tmp/log"
"$bin" --deny-warnings --allow counted-loop "$tmp" 2>"$tmp/log"
[[ ! -s $tmp/log ]]
status=0
"$bin" --deny-warnings - <<<"$loop" 2>"$tmp/log" || status=$?
[[ $status == 1 ]]
grep -Fq '<stdin>:1:1: error[counted-loop]' "$tmp/log"
for arg in --invalid missing.goose --allow; do
    status=0
    "$bin" "$arg" 2>"$tmp/log" || status=$?
    [[ $status == 2 && -s $tmp/log ]]
done
"$bin" --list >"$tmp/list"
[[ $(wc -l <"$tmp/list") == 9 ]]
"$bin" --deny-warnings main.goose diagnostics.goose lint tests/facts.goose tests/rules.goose tests/cases
"$bin" --explain counted-loop > "$tmp/help"
grep -Fq 'for i in items.len' "$tmp/help"
"$bin" -A all -W counted-loop - <<<"print(xs[xs.len]); $loop" 2>"$tmp/log"
grep -Fq 'warning[counted-loop]' "$tmp/log"
if grep -Fq 'index-len' "$tmp/log"; then exit 1; fi
grep -Fq '^^^' "$tmp/log"
grep -Fq '= help: use the length' "$tmp/log"
"$bin" -D all - <<<'n as! u8' 2>"$tmp/log"
[[ ! -s $tmp/log ]]
status=0
"$bin" -D restriction - <<<'n as! u8' 2>"$tmp/log" || status=$?
[[ $status == 1 ]]
grep -Fq 'error[unchecked-cast]' "$tmp/log"
status=0
"$bin" - <<<'print(xs[xs.len]);' 2>"$tmp/log" || status=$?
[[ $status == 1 ]]
grep -Fq 'error[index-len]' "$tmp/log"
"$bin" -W correctness - <<<'print(xs[xs.len]);' 2>"$tmp/log"
grep -Fq 'warning[index-len]' "$tmp/log"
printf '%s\n' "$loop" > "$tmp/a\"b.goose"
"$bin" --format json-lines "$tmp/a\"b.goose" >"$tmp/json" 2>"$tmp/log"
[[ ! -s $tmp/log ]]
grep -Fq 'a\"b.goose","line":1,"column":1,"length":3,"rule":"counted-loop"' "$tmp/json"
status=0
"$bin" - <<<'{ var x = 1; x = x; print(x); }' 2>"$tmp/log" || status=$?
[[ $status == 0 ]]
grep -Fq 'warning[self-assignment]' "$tmp/log"
status=0
"$bin" --deny-warnings - <<<'{ var x = 1; x = x; print(x); }' 2>"$tmp/log" || status=$?
[[ $status == 1 ]]
grep -Fq 'error[self-assignment]' "$tmp/log"
status=0
"$bin" - <<<'print(xs[-1]);' 2>"$tmp/log" || status=$?
[[ $status == 1 ]]
grep -Fq 'error[negative-index]' "$tmp/log"
"$bin" -W correctness - <<<'print(xs[-1]);' 2>"$tmp/log"
grep -Fq 'warning[negative-index]' "$tmp/log"
"$bin" -A negative-index - <<<'print(xs[-1]);' 2>"$tmp/log"
[[ ! -s "$tmp/log" ]]
for id in typo append-str manual-append copy-len empty-append double-copy copy-into; do
    status=0
    "$bin" -A "$id" 2>"$tmp/log" || status=$?
    [[ $status == 2 ]]
done
