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

# Compiler span facts: compare node_span live with `check --diagnostics json`
# fields (severity, file, line, col, endLine, endCol) for an integer and a
# string error. This keeps the front end's byte columns tied to the compiler.
span_int_src=$'fn span() {\n    let x: u8 = 300;\n}\n'
span_str_src=$'fn span() {\n    let xs: i64 = "no";\n}\n'
printf '%s' "$span_int_src" >"$tmp/span_int.goose"
printf '%s' "$span_str_src" >"$tmp/span_str.goose"
diag_int=$("$compiler" check "$tmp/span_int.goose" --offline --diagnostics json 2>/dev/null || true)
diag_str=$("$compiler" check "$tmp/span_str.goose" --offline --diagnostics json 2>/dev/null || true)
grep -Fq '"severity": "error"' <<<"$diag_int"
grep -Fq "\"file\": \"$tmp/span_int.goose\"" <<<"$diag_int"
grep -Fq '"severity": "error"' <<<"$diag_str"
grep -Fq "\"file\": \"$tmp/span_str.goose\"" <<<"$diag_str"
int_fields=$(sed -n 's/.*"line": \([0-9][0-9]*\), "col": \([0-9][0-9]*\), "endLine": \([0-9][0-9]*\), "endCol": \([0-9][0-9]*\).*/\1 \2 \3 \4/p' <<<"$diag_int" | head -1)
str_fields=$(sed -n 's/.*"line": \([0-9][0-9]*\), "col": \([0-9][0-9]*\), "endLine": \([0-9][0-9]*\), "endCol": \([0-9][0-9]*\).*/\1 \2 \3 \4/p' <<<"$diag_str" | head -1)
[[ -n $int_fields && -n $str_fields ]]
"$compiler" build tests/span_probe.goose --offline -o "$tmp/span_probe" >/dev/null
mapfile -t probe_fields < <("$tmp/span_probe" "$span_int_src" "$span_str_src")
[[ ${probe_fields[0]:-} == "$int_fields" ]] || { echo "span mismatch: compiler [$int_fields] probe [${probe_fields[0]:-}]" >&2; exit 1; }
[[ ${probe_fields[1]:-} == "$str_fields" ]] || { echo "span mismatch: compiler [$str_fields] probe [${probe_fields[1]:-}]" >&2; exit 1; }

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

# LSP facts: definition for `value` in the clean fixture must agree with our
# binding span. The server also publishes an empty diagnostics list.
lsp_file=$PWD/tests/ui/lsp_binding.goose
lsp_uri="file://$lsp_file"
lsp_text=$(sed ':a;N;$!ba;s/\n/\\n/g' tests/ui/lsp_binding.goose)
lsp_init=$(printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"processId":null,"rootUri":null,"capabilities":{"general":{"positionEncodings":["utf-8"]}},"initializationOptions":{"entryFiles":["%s"]}}}' "$lsp_file")
lsp_open=$(printf '{"jsonrpc":"2.0","method":"textDocument/didOpen","params":{"textDocument":{"uri":"%s","languageId":"goose","version":1,"text":"%s"}}}' "$lsp_uri" "$lsp_text")
lsp_def=$(printf '{"jsonrpc":"2.0","id":2,"method":"textDocument/definition","params":{"textDocument":{"uri":"%s"},"position":{"line":3,"character":18}}}' "$lsp_uri")
lsp_inited='{"jsonrpc":"2.0","method":"initialized","params":{}}'
lsp_shut='{"jsonrpc":"2.0","id":3,"method":"shutdown","params":null}'
lsp_exit='{"jsonrpc":"2.0","method":"exit"}'
{
    for msg in "$lsp_init" "$lsp_inited" "$lsp_open" "$lsp_def" "$lsp_shut" "$lsp_exit"; do
        printf 'Content-Length: %d\r\n\r\n%s' "${#msg}" "$msg"
    done
} >"$tmp/lsp_in"
timeout 15 "$compiler" lsp --stdio <"$tmp/lsp_in" >"$tmp/lsp_out" 2>"$tmp/lsp_err"
tr -d '\r' <"$tmp/lsp_out" | grep -Fq '"diagnostics":[]'
lsp_coords=$(tr -d '\r' <"$tmp/lsp_out" | sed -n 's/.*"id":2,"result":.*"range":{"start":{"line":\([0-9]*\),"character":\([0-9]*\)},"end":{"line":\([0-9]*\),"character":\([0-9]*\)}}.*/\1 \2 \3 \4/p' | head -1)
[[ -n $lsp_coords ]]
read -r sl sc el ec <<<"$lsp_coords"
lsp_fields="$((sl + 1)) $((sc + 1)) $((el + 1)) $((ec + 1))"
lsp_probe_raw=$(cat tests/ui/lsp_binding.goose; printf x); lsp_probe_raw=${lsp_probe_raw%x}
lsp_binding=$("$tmp/span_probe" "$lsp_probe_raw" "$lsp_probe_raw" "$lsp_probe_raw" value | sed -n '3p')
[[ $lsp_binding == "$lsp_fields" ]] || { echo "LSP mismatch: lsp [$lsp_fields] binding [$lsp_binding]" >&2; exit 1; }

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
