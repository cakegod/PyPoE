#!/usr/bin/env bash
# Exact-output UI tests. Every .goose case has exact text and JSON Lines
# expectations; clean cases have empty expectation files. Compiler facts
# validate that fixtures are valid Goose and that index-len lines keep checks.
set -euo pipefail
bin=$1
tmp=$(mktemp -d .cache/goose/ui.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
compiler=tools/goose
"$compiler" version >/dev/null

for file in tests/ui/*.goose; do
    base=${file%.goose}
    args=()
    if [[ -f $base.args ]]; then mapfile -t args < "$base.args"; fi
    status=0
    "$bin" --format text "${args[@]}" --deny-warnings "$file" >"$tmp/stdout" 2>"$tmp/stderr" || status=$?
    cmp "$base.stderr" "$tmp/stderr"
    [[ ! -s $tmp/stdout ]]
    expected=0
    if [[ -s $base.stderr ]]; then expected=1; fi
    [[ $status == $expected ]]
    status=0
    "$bin" --format json-lines "${args[@]}" --deny-warnings "$file" >"$tmp/jsonl" 2>"$tmp/stderr" || status=$?
    cmp "$base.jsonl" "$tmp/jsonl"
    [[ ! -s $tmp/stderr ]]
    [[ $status == $expected ]]
    # Exact compiler validation: every fixture is valid Goose and clean check
    # JSON has no diagnostics.
    diagnostics=$("$compiler" check "$file" --offline --diagnostics json)
    [[ $diagnostics == "[]" ]] || { echo "$file: unexpected compiler diagnostics: $diagnostics" >&2; exit 1; }
done

# Compiler BCE facts: every index_len finding line must keep exactly one
# bounds check, while the near-miss safe lines elide their checks.
"$compiler" check tests/ui/index_len.goose --offline --bce-lines 2>"$tmp/bce"
while IFS= read -r entry; do
    line=$(sed -n 's/.*"line":\([0-9][0-9]*\).*/\1/p' <<<"$entry")
    grep -Fq "tests/ui/index_len.goose:$line: 0 elided, 1 kept" "$tmp/bce"
done < tests/ui/index_len.jsonl
"$compiler" check tests/ui/index_len_clean.goose --offline --bce-lines 2>"$tmp/bce-clean"
safe_line=$(grep -n 'xs\[xs.len - 1\]' tests/ui/index_len_clean.goose | head -1 | cut -d: -f1)
slice_line=$(grep -n 'xs\[\.\.xs.len\]' tests/ui/index_len_clean.goose | head -1 | cut -d: -f1)
grep -Eq "tests/ui/index_len_clean.goose:$safe_line: [1-9][0-9]* elided, 0 kept" "$tmp/bce-clean"
grep -Eq "tests/ui/index_len_clean.goose:$slice_line: [1-9][0-9]* elided, 0 kept" "$tmp/bce-clean"

# Generated C facts: the pinned compiler keeps a GS_IDX check at every line
# reported by index-len. The line argument is the exact 1-based source line.
mkdir -p "$tmp/bin"
"$compiler" build tests/ui/index_len.goose --offline -o "$tmp/bin/index_len" >/dev/null
cfile=$(find .cache/goose/home/build/prog -maxdepth 2 -name 'index_len.c' -printf '%T@ %p\n' | sort -n | tail -1 | cut -d' ' -f2-)
[[ -n $cfile ]]
while IFS= read -r entry; do
    line=$(sed -n 's/.*"line":\([0-9][0-9]*\).*/\1/p' <<<"$entry")
    grep -Fq "gs_file0, $line)]" "$cfile" || { echo "tests/ui/index_len.goose: missing kept check for line $line" >&2; exit 1; }
done < tests/ui/index_len.jsonl
