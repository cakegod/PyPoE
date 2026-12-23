#!/usr/bin/env bash
# Differential compiler/linter matrix over expression typing. Every generated
# program is compiled by the real compiler against i64[>..], u64[>..] and the
# expression's natural element type. Soundness: compiler rejection means the
# linter must emit no finding at all. Agreement: compiler acceptance means the
# linter reports push-loop-append there or declares the element type unknown.
set -euo pipefail
bin=${1:-.cache/goose/goose-lint}
goose=tools/goose
tmp=$(mktemp -d .cache/goose/typematrix.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
probe="$tmp/type_matrix_probe"
"$goose" build tests/type_matrix_probe.goose --offline -o "$probe" >/dev/null

rows=0
accepted=0
rejected=0
reported=0
unknown=0
rewrite_rejected=0
soundness_violations=0
agreement_violations=0

compile_probe() {
    # $1 label, $2 params, $3 expression, $4 destination element type
    local label=$1 decls=$2 expr=$3 dest=$4
    rows=$((rows + 1))
    local file="$tmp/row_$rows.goose"
    if [[ -z $decls ]]; then
        printf 'fn f() {\n    var out: %s[>..] = [];\n    let xs = [%s];\n    for item in xs {\n        out.push(item);\n    }\n}\n' \
            "$dest" "$expr" >"$file"
    else
        printf 'fn f(%s) {\n    var out: %s[>..] = [];\n    let xs = [%s];\n    for item in xs {\n        out.push(item);\n    }\n}\n' \
            "$decls" "$dest" "$expr" >"$file"
    fi
    local cstatus=0
    "$goose" check "$file" --offline >"$tmp/compiler.out" 2>&1 || cstatus=$?
    local lstatus=0
    "$bin" --deny-warnings --format short "$file" >"$tmp/lint.out" 2>"$tmp/lint.err" || lstatus=$?
    if [[ $cstatus -eq 0 ]]; then
        accepted=$((accepted + 1))
        # The suggestion is only valid when the append rewrite also compiles.
        local rewrite="$tmp/row_$rows.append.goose"
        printf 'fn f(%s) {\n    var out: %s[>..] = [];\n    let xs = [%s];\n    out.append(xs);\n}\n' \
            "$decls" "$dest" "$expr" >"$rewrite"
        local astatus=0
        "$goose" check "$rewrite" --offline >"$tmp/append.out" 2>&1 || astatus=$?
        if [[ $lstatus -eq 0 ]]; then
            if [[ $astatus -eq 0 ]]; then
                local fact
                fact=$("$probe" "$file" 2>/dev/null || printf 'unknown')
                if [[ $fact == unknown ]]; then
                    unknown=$((unknown + 1))
                else
                    echo "AGREEMENT VIOLATION (silent but fact=$fact): $label dest=$dest expr=[$expr]" >&2
                    agreement_violations=$((agreement_violations + 1))
                fi
            else
                # Push accepts implicit widening but append does not; silence is required.
                rewrite_rejected=$((rewrite_rejected + 1))
            fi
        else
            if grep -Fq 'error[push-loop-append]' "$tmp/lint.err" \
                && [[ $(grep -c 'error\[' "$tmp/lint.err") -eq 1 ]] \
                && [[ $astatus -eq 0 ]]; then
                reported=$((reported + 1))
            else
                echo "AGREEMENT VIOLATION (unexpected finding or rejected append): $label dest=$dest expr=[$expr]" >&2
                cat "$tmp/lint.err" >&2
                agreement_violations=$((agreement_violations + 1))
            fi
        fi
    else
        rejected=$((rejected + 1))
        if [[ $lstatus -ne 0 || -s $tmp/lint.err || -s $tmp/lint.out ]]; then
            echo "SOUNDNESS VIOLATION (compiler rejected): $label dest=$dest expr=[$expr]" >&2
            cat "$tmp/lint.err" >&2
            soundness_violations=$((soundness_violations + 1))
        fi
    fi
}

run_expr() {
    # $1 label, $2 params, $3 expression, $4 natural type
    local label=$1 decls=$2 expr=$3 natural=$4
    compile_probe "$label" "$decls" "$expr" i64
    compile_probe "$label" "$decls" "$expr" u64
    if [[ $natural != i64 && $natural != u64 ]]; then
        compile_probe "$label" "$decls" "$expr" "$natural"
    fi
}

types=(i8 i16 i32 i64 u8 u16 u32 u64 bool f32 f64 'i64[:]')

for t in "${types[@]}"; do
    safe=${t//:/_}
    run_expr "unary-minus-$safe" "x: $t" '-x' "$t"
    run_expr "unary-not-$safe" "x: $t" '!x' bool
    run_expr "unary-bitnot-$safe" "x: $t" '~x' "$t"
    run_expr "paren-$safe" "x: $t" '(x)' "$t"
    run_expr "paren2-$safe" "x: $t" '((x))' "$t"
    run_expr "cast-i64-$safe" "x: $t" 'x as i64' i64
    run_expr "cast-u64-$safe" "x: $t" 'x as u64' u64
    for op in '+' '-' '*' '/' '%' '&' '|' '^' '<<' '>>'; do
        run_expr "binary-$safe-$op" "x: $t, y: $t" "x $op y" "$t"
    done
    for op in '<' '>' '<=' '>=' '==' '!='; do
        run_expr "compare-$safe-$op" "x: $t, y: $t" "x $op y" bool
    done
    run_expr "paren-binary-$safe" "x: $t, y: $t" '(x) + (y)' "$t"
    run_expr "array-element-$safe" "arr: $t[2]" 'arr[0]' "$t"
done

# One slice type used as a source and for element indexing.
run_expr "slice-index-0" "sl: i64[:]" 'sl[0]' i64
run_expr "slice-index-1" "sl: i64[:]" 'sl[1]' i64

# Decimal, hexadecimal and underscore literals, including boundaries.
run_expr "decimal-0" '' '0' i64
run_expr "decimal-1" '' '1' i64
run_expr "decimal-1000" '' '1_000' i64
run_expr "decimal-i64max" '' '9223372036854775807' i64
run_expr "decimal-2p63" '' '9223372036854775808' u64
run_expr "decimal-u64max" '' '18446744073709551615' u64
run_expr "decimal-oversized" '' '18446744073709551616' i64
run_expr "decimal-oversized2" '' '999999999999999999999999999999' i64
run_expr "hex-0" '' '0x0' i64
run_expr "hex-ff" '' '0xff' i64
run_expr "hex-FF" '' '0xFF' i64
run_expr "hex-i64max" '' '0x7fffffffffffffff' i64
run_expr "hex-2p63" '' '0x8000000000000000' u64
run_expr "hex-u64max" '' '0xffffffffffffffff' u64
run_expr "hex-oversized" '' '0x10000000000000000' i64
run_expr "underscore-decimal" '' '1_000_000' i64
run_expr "underscore-hex-u64max" '' '0xffff_ffff_ffff_ffff' u64
run_expr "underscore-hex-2p63" '' '0x8000_0000_0000_0000' u64

# Negative boundary literals and i64.min spellings.
run_expr "negative-zero" '' '-0' i64
run_expr "negative-one" '' '-1' i64
run_expr "negative-underscore" '' '-1_000' i64
run_expr "negative-i64min-decimal" '' '-9223372036854775808' i64
run_expr "negative-i64min-hex" '' '-0x8000000000000000' i64
run_expr "negative-i64min-paren" '' '-(9223372036854775808)' i64
run_expr "negative-i64min-underscore" '' '-0x8000_0000_0000_0000' i64
run_expr "negative-i64max" '' '-9223372036854775807' i64
run_expr "negative-oversized" '' '-18446744073709551615' i64
run_expr "negative-oversized2" '' '-18446744073709551616' i64

# Bitnot constants and shift left-constant signedness rules.
run_expr "bitnot-one" '' '~1' i64
run_expr "bitnot-zero" '' '~0x0' i64
run_expr "bitnot-i64max" '' '~0x7fffffffffffffff' i64
run_expr "bitnot-2p63" '' '~0x8000000000000000' u64
run_expr "bitnot-u64max" '' '~0xffffffffffffffff' u64
run_expr "bitnot-underscore" '' '~1_000' i64
run_expr "shift-literal" '' '1 << 2' i64
run_expr "shift-underscore" '' '1_0 << 3' i64
run_expr "shift-2p63-left" '' '9223372036854775808 << 1' u64
run_expr "shift-hex-2p63-left" '' '0x8000000000000000 << 1' u64
run_expr "shift-u64max-left" '' '0xffffffffffffffff << 1' u64
run_expr "shift-u64-cast-left" '' '(1 as u64) << 1' u64
run_expr "shift-const-bitnot-left" '' '(~0xffffffffffffffff) << (1 as u64)' i64
run_expr "shift-const-bitnot-2p63-left" '' '(~0x8000000000000000) << 1' i64
run_expr "shift-i64min-left" '' '-9223372036854775808 << 1' i64
run_expr "shift-u64-count" '' '1 << 9223372036854775808' i64
run_expr "shift-u64-count-right" '' '1 >> 9223372036854775808' i64
run_expr "shift-u64max-right" '' '0xffff_ffff_ffff_ffff >> 1' u64
run_expr "shift-wide-count" '' '1 << 64' i64

# Casts from literals and float/bool sources.
for target in i8 i16 i32 i64 u8 u16 u32 u64 f32 f64 bool 'i64[:]'; do
    safe=${target//:/_}
    run_expr "cast-literal-$safe" '' "1 as $target" "$target"
done
run_expr "cast-float-f32" '' '1.5 as f32' f32
run_expr "cast-float-f64" '' '1.5 as f64' f64
run_expr "cast-float-i64" '' '1.5 as i64' i64
run_expr "cast-float-i32" '' '1.5 as i32' i32
run_expr "cast-bool-i64" '' 'true as i64' i64
run_expr "cast-char-i64" '' "'a' as i64" i64

# Array literal elements.
run_expr "array-literal-element" '' '[1, 2][0]' i64
run_expr "array-literal-hex-element" '' '[0x10, 0x20][1]' i64
run_expr "array-literal-underscore-element" '' '[1_0, 2_0][0]' i64
run_expr "array-literal-u64-element" '' '[9223372036854775808][0]' u64
run_expr "array-literal-i64min-element" '' '[-9223372036854775808][0]' i64
run_expr "array-literal-mixed-rejected" '' '[1, 9223372036854775808][0]' i64

rewritable=$((accepted - rewrite_rejected))
ratio=$(awk -v r="$reported" -v a="$rewritable" 'BEGIN { if (a == 0) print "0.00"; else printf "%.2f", 100 * r / a; }')
echo "type_matrix: rows=$rows accepted=$accepted reported=$reported unknown=$unknown rewrite_rejected=$rewrite_rejected rejected=$rejected soundness_violations=$soundness_violations agreement_violations=$agreement_violations agreement=$reported/$rewritable (${ratio}%)"
[[ $soundness_violations -eq 0 && $agreement_violations -eq 0 ]]
