#!/usr/bin/env bash
# Framework regression tests named by migration feedback point
# (docs/plans/goose-test-feedback.md). Each block fails before its fix.
set -uo pipefail
mkdir -p .cache/goose
out=$(mktemp -d .cache/goose/feedback-XXXXXXXX)
cleanup() {
    rm -rf "$out" .cache/goose/feedback-snapshot
    rm -f .cache/goose/history/tests/feedback/*.failed .cache/goose/history/tests/feedback/*.approved
}
trap cleanup EXIT
failures=0
fail() { printf 'FEEDBACK FAIL: %s\n' "$*" >&2; failures=$((failures + 1)); }

run_status() {
    local label=$1 expected=$2; shift 2
    local log="$out/$label.log" rc=0
    "$@" >"$log" 2>&1 || rc=$?
    if (( rc != expected )); then
        fail "$label: exit $rc, expected $expected"
        tail -20 "$log" >&2
        return 1
    fi
    return 0
}
must_grep() {
    local label=$1 pattern=$2
    if ! grep -Fq -- "$pattern" "$out/$label.log"; then
        fail "$label: missing [$pattern]"
        tail -20 "$out/$label.log" >&2
    fi
}
must_not_grep() {
    local label=$1 pattern=$2
    if grep -Fq -- "$pattern" "$out/$label.log"; then
        fail "$label: unexpected [$pattern]"
    fi
}
must_grep_count() {
    local label=$1 pattern=$2 expected=$3 count
    count=$(grep -Fc -- "$pattern" "$out/$label.log" || true)
    if [[ $count != "$expected" ]]; then fail "$label: [$pattern] count $count, expected $expected"; fi
}
file_count() {
    local what=$1 file=$2 pattern=$3 expected=$4 count
    count=$(grep -Fc -- "$pattern" "$file" || true)
    if [[ $count != "$expected" ]]; then fail "$what: $file [$pattern] count $count, expected $expected"; fi
}
must_line_count() {
    local label=$1 file=$2 expected=$3 count
    count=$(wc -l <"$file" | tr -d ' ')
    if [[ $count != "$expected" ]]; then fail "$label: $file has $count lines, expected $expected"; fi
}
must_log_lines() {
    local label=$1 expected=$2 count
    count=$(grep -vc '^built ' "$out/$label.log" || true)
    if [[ $count != "$expected" ]]; then fail "$label: $count output lines, expected $expected"; fi
}
must_file_grep() {
    local file=$1 pattern=$2
    if ! grep -Fq -- "$pattern" "$file"; then fail "docs: $file missing [$pattern]"; fi
}

# B1: suite basename collides with an imported package/module.
run_status B1_collision 0 ./goose-test run tests/collision.goose --native --jobs 2 --quiet
must_grep B1_collision '1 passed, 0 failed, 0 skipped; 0 iterations'
run_status B1_package 0 ./goose-test run tests/feedback/process.goose --native --quiet
must_grep B1_package '1 passed, 0 failed, 0 skipped; 0 iterations'

# B2, B3, B4: private same_json, ProcessOptions/Command and put_fixture/put
# must not collide with project helpers in imported packages.
run_status B2_B3_B4_imports 0 ./goose-test run tests/feedback/imports.goose --native --quiet
must_grep B2_B3_B4_imports '1 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=5'

# M1: suite argv after -- reach t.raw_args()/first_raw_arg() on both backends,
# and the runner passes the trailing count, not a fixed argv layout.
run_status M1_args 0 ./goose-test verify tests/feedback/args.goose --jobs 2 --quiet -- alpha 'beta gamma'
must_grep M1_args '[debug] 1 passed, 0 failed, 0 skipped'
must_grep M1_args '[native] 1 passed, 0 failed, 0 skipped'
run_status M1_args_empty 0 ./goose-test verify tests/feedback/args_empty.goose --jobs 2 --quiet
must_grep M1_args_empty '[debug] 1 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=2'
must_grep M1_args_empty '[native] 1 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=2'

# M2: t.fail records one assertion and --strict accepts a fail-only test.
run_status M2_failcount 1 ./goose-test run tests/feedback/failcount.goose --debug --strict --quiet
must_grep M2_failcount 'FAIL failcount::test_fail_only: failcount.goose:5: failure: explicit failure'
must_grep M2_failcount 'assertions=1'
must_not_grep M2_failcount 'no assertions'

# M3: assertion failures include test, file, line, expected, actual and reason.
M3_cases=(
  'test_truth|messages.goose:3:|expected true, got false|[reason one]|'
  'test_prefix|messages.goose:4:|expected prefix gem, got item|[prefix reason]|'
  'test_row|messages.goose:5:|row '\''has space'\'': expected 2, got 1|[eq reason]|messages::test_row[has%20space]'
  'test_approx|messages.goose:6:|expected 2.0 +/- 0.1, got 1.0|[tol reason]|'
  'test_contains|messages.goose:7:|expected to contain zz in abc|[needle reason]|'
)
for entry in "${M3_cases[@]}"; do
    IFS='|' read -r name p1 p2 p3 p4 <<<"$entry"
    run_status "M3_$name" 1 ./goose-test run tests/feedback/messages.goose --debug --filter "$name" --quiet
    must_grep "M3_$name" "FAIL messages::$name"
    must_grep "M3_$name" "$p1"
    must_grep "M3_$name" "$p2"
    must_grep "M3_$name" "$p3"
    if [[ -n $p4 ]]; then must_grep "M3_$name" "$p4"; fi
done

# M4, M5, m3: typed assertions, fixture helpers in testing and arbitrary links.
run_status M4_M5_assertions 0 ./goose-test run tests/feedback/assertions.goose --native --quiet
must_grep M4_M5_assertions '2 passed, 0 failed, 0 skipped; 0 iterations; functions=2, assertions=19'
run_status M4_M5_fixtures 0 ./goose-test run tests/feedback/fixtures.goose --native --quiet
must_grep M4_M5_fixtures '1 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=13'
run_status M4_m3_contains_fail 1 ./goose-test run tests/feedback/assertions_fail.goose --debug --filter test_contains_item --quiet
must_grep M4_m3_contains_fail 'assertions_fail.goose:3: failure: expected collection to contain 3, got [1, 2] [item reason]'
run_status M4_m3_same_items_fail 1 ./goose-test run tests/feedback/assertions_fail.goose --debug --filter test_same_items --quiet
must_grep M4_m3_same_items_fail 'assertions_fail.goose:4: failure: item 1 differs: expected 3, got 2 [items reason]'
run_status M4_m3_less_fail 1 ./goose-test run tests/feedback/assertions_fail.goose --debug --filter test_less --quiet
must_grep M4_m3_less_fail 'assertions_fail.goose:5: failure: expected 3 < 2 [less reason]'
run_status m3_same_file_fail 1 ./goose-test run tests/feedback/assertions_fail.goose --debug --filter test_same_file --quiet
must_grep m3_same_file_fail 'assertions_fail.goose:10: failure: expected same file: '
must_grep m3_same_file_fail 'have different device/inode [identity reason]'

# M6: environment overlays ambient env; clear_environment replaces; legacy
# command() keeps replace semantics.
run_status M6_env 0 env GT_BASE=kept ./goose-test verify tests/feedback/env.goose --jobs 2 --quiet
must_grep M6_env '[debug] 5 passed, 0 failed, 0 skipped'
must_grep M6_env '[native] 5 passed, 0 failed, 0 skipped'

# M7: t.expect failures show argv, cwd, env mode, stdout/stderr, bounded tail
# with explicit omitted-byte marker, and preserved scratch with --keep-failed.
run_status M7_diag 1 ./goose-test run tests/feedback/diagnostics.goose --debug --filter test_diag --quiet --keep-failed
must_grep M7_diag 'FAIL diagnostics::test_diag: diagnostics.goose:6: failure: expected exit 0, got 3'
must_grep M7_diag "argv: /bin/sh -c 'printf out; printf err >&2; exit 3'"
must_grep M7_diag 'cwd: /tmp'
must_grep M7_diag "env: inherit+overlay [GT_FLAG]"
must_not_grep M7_diag 'GT_FLAG=1'
must_grep M7_diag 'stdout (3 bytes): out'
must_grep M7_diag 'stderr (3 bytes): err'
must_grep M7_diag 'preserved scratch: '
preserved=$(sed -n 's/^Preserved fixtures: //p' "$out/M7_diag.log" | head -1)
if [[ -n $preserved && -d $preserved ]]; then rm -rf "$preserved"; else fail "M7_diag: preserved scratch missing: $preserved"; fi
run_status M7_long 1 ./goose-test run tests/feedback/diagnostics.goose --debug --filter test_long --quiet
must_grep M7_long 'expected exit 0, got 5'
must_grep M7_long 'stdout (3000 bytes): '
must_grep M7_long '[1464 bytes omitted]'
must_grep M7_long 'stderr (0 bytes): '
if (( $(wc -c <"$out/M7_long.log") > 6000 )); then fail "M7_long: output was not bounded"; fi

# M8, m1: display labels with spaces, duplicate suffixing, multiple tables,
# list --rows, JSON names and raw/encoded/display filter selection.
run_status M8_labels 0 ./goose-test run tests/feedback/labels.goose --native --quiet --json "$out/labels.jsonl"
must_grep M8_labels '7 passed, 0 failed, 0 skipped; 7 iterations; functions=1, assertions=7'
grep -Fq 'labels::test_labels[Ice%20Nova]' "$out/labels.jsonl" || fail 'M8 JSON: missing encoded Ice Nova row'
grep -Fq 'labels::test_labels[dup#2]' "$out/labels.jsonl" || fail 'M8 JSON: missing duplicate suffix row'
must_line_count M8_json "$out/labels.jsonl" 8
run_status M8_list 0 ./goose-test list tests/feedback/labels.goose
must_grep M8_list 'labels::test_labels'
must_line_count M8_list "$out/M8_list.log" 1
run_status M8_rows 0 ./goose-test list tests/feedback/labels.goose --rows
must_grep M8_rows 'labels::test_labels[Ice%20Nova]'
must_grep M8_rows 'labels::test_labels[dup#2]'
must_grep M8_rows 'labels::test_labels[3]'
must_log_lines M8_rows 7
for filter in 'Ice Nova' 'Ice%20Nova'; do
    label="M8_filter_${filter// /_}"
    run_status "$label" 0 ./goose-test run tests/feedback/labels.goose --native --quiet --filter "labels::test_labels[$filter]"
    must_grep "$label" '1 passed, 0 failed, 0 skipped; 1 iterations'
done
run_status M8_filter_dup 0 ./goose-test run tests/feedback/labels.goose --native --quiet --filter 'labels::test_labels[dup]'
must_grep M8_filter_dup '1 passed, 0 failed, 0 skipped; 1 iterations'
run_status property_id 1 ./goose-test run tests/guards.goose --debug --filter 'guards::test_property[seed=12,case=1]'
must_grep property_id 'FAIL guards::test_property[seed=12,case=1]'
run_status mixed_rows 0 ./goose-test list tests/feedback/identity.goose --rows
for id in @1 1 1a same 'same#2'; do
    must_grep_count mixed_rows "identity::test_mixed[$id]" 1
    run_status exact 0 ./goose-test run tests/feedback/identity.goose --debug --filter "identity::test_mixed[$id]"
    must_grep exact '1 passed, 0 failed'
done
run_status display 0 ./goose-test verify tests/feedback/identity.goose --filter 'test_mixed[=same]'
must_grep_count display '3 passed, 0 failed' 2
run_status M8_filter_dup2 0 ./goose-test run tests/feedback/labels.goose --native --quiet --filter 'labels::test_labels[dup#2]'
must_grep M8_filter_dup2 '1 passed, 0 failed, 0 skipped; 1 iterations'
run_status M8_filter_numeric 0 ./goose-test run tests/feedback/labels.goose --native --quiet --filter 'labels::test_labels[3]'
must_grep M8_filter_numeric '1 passed, 0 failed, 0 skipped; 1 iterations'
run_status M8_labels_fail 1 ./goose-test run tests/feedback/labels_fail.goose --debug --json "$out/labels_fail.jsonl"
must_grep M8_labels_fail 'FAIL labels_fail::test_space[Ice%20Nova]: labels_fail.goose:2:'
must_grep M8_labels_fail "row 'Ice Nova': space row"
grep -Fq 'labels_fail::test_space[Ice%20Nova]' "$out/labels_fail.jsonl" || fail 'M8 fail JSON: missing encoded name'

# M9: list, list --rows, check, verify, summary, JSONL and JUnit counts agree.
run_status M9_counts 0 ./goose-test run tests/feedback/counts.goose --native --quiet --json "$out/counts.jsonl" --junit "$out/counts.xml"
must_grep M9_counts '4 passed, 0 failed, 0 skipped; 3 iterations; functions=2, assertions=4'
grep -Fq '{"type":"summary","label":"","suite":"tests/feedback/counts.goose","passed":4,"failed":0,"skipped":0,"pending":0,"approved":0,"functions":2,"iterations":3,"assertions":4,"seed":1}' "$out/counts.jsonl" || fail 'M9 JSON summary mismatch'
must_line_count M9_json "$out/counts.jsonl" 5
grep -Fq '<testsuite tests="4" failures="0" skipped="0" pending="0" approved="0" functions="2" iterations="3" assertions="4" suite="tests/feedback/counts.goose" label="">' "$out/counts.xml" || fail 'M9 JUnit counts mismatch'
run_status M9_check 0 ./goose-test check tests/feedback/counts.goose
run_status M9_list 0 ./goose-test list tests/feedback/counts.goose
must_line_count M9_list "$out/M9_list.log" 2
run_status M9_rows 0 ./goose-test list tests/feedback/counts.goose --rows
must_log_lines M9_rows 4
run_status M9_verify 0 ./goose-test verify tests/feedback/counts.goose --jobs 2 --quiet --json "$out/verify.jsonl" --junit "$out/verify.xml"
must_grep M9_verify '[debug] 4 passed, 0 failed, 0 skipped; 3 iterations; functions=2, assertions=4'
must_grep M9_verify '[native] 4 passed, 0 failed, 0 skipped; 3 iterations; functions=2, assertions=4'
grep -Fq '"label":"debug"' "$out/verify.jsonl" || fail 'M9 verify JSON missing debug label'
grep -Fq '"label":"native"' "$out/verify.jsonl" || fail 'M9 verify JSON missing native label'
must_line_count M9_verify_json "$out/verify.jsonl" 10
file_count M9_verify_xml "$out/verify.xml" 'label="debug"' 1
file_count M9_verify_xml "$out/verify.xml" 'label="native"' 1
run_status M9_verify_many 0 ./goose-test verify-many tests/feedback/counts.goose tests/feedback/labels.goose --suite-jobs 2 --jobs 2 --quiet --json "$out/many.jsonl" --junit "$out/many.xml"
must_grep M9_verify_many 'aggregate: 22 passed, 0 failed, 0 skipped; 20 iterations; functions=6, assertions=22, pending=0, approved=0, suites=2'
must_line_count M9_many_json "$out/many.jsonl" 26
file_count M9_many_xml "$out/many.xml" '<testsuite ' 4
file_count M9_many_xml "$out/many.xml" '<testsuites>' 1
grep -Fq '<testsuite tests="4" failures="0" skipped="0" pending="0" approved="0" functions="2" iterations="3" assertions="4" suite="tests/feedback/counts.goose" label="debug">' "$out/many.xml" || fail 'M9 verify-many XML missing debug suite'
grep -Fq '<testsuite tests="7" failures="0" skipped="0" pending="0" approved="0" functions="1" iterations="7" assertions="7" suite="tests/feedback/labels.goose" label="native">' "$out/many.xml" || fail 'M9 verify-many XML missing native suite'
run_status M9_verify_many_fail 3 ./goose-test verify-many tests/feedback/counts.goose tests/feedback/helper_bad.goose --suite-jobs 2 --jobs 2 --quiet --json "$out/many_fail.jsonl" --junit "$out/many_fail.xml"
must_grep M9_verify_many_fail '[debug] FAIL tests/feedback/helper_bad.goose: suite failed before running (exit 3)'
must_grep M9_verify_many_fail '[native] FAIL tests/feedback/helper_bad.goose: suite failed before running (exit 3)'
must_grep M9_verify_many_fail '[debug] goose runtime error: helper helper at tests/feedback/helper_bad.goose:2'
must_grep M9_verify_many_fail '[native] goose runtime error: helper helper at tests/feedback/helper_bad.goose:2'
must_grep M9_verify_many_fail 'aggregate: 8 passed, 2 failed, 0 skipped; 6 iterations; functions=4, assertions=8, pending=0, approved=0, suites=2'
must_grep M9_verify_many_fail '[debug] 0 passed, 1 failed, 0 skipped; 0 iterations; functions=0, assertions=0, pending=0, approved=0, seed=1'
must_line_count M9_many_fail_json "$out/many_fail.jsonl" 12
grep -Fq '{"type":"summary","label":"debug","suite":"tests/feedback/helper_bad.goose","passed":0,"failed":1,"skipped":0,"pending":0,"approved":0,"functions":0,"iterations":0,"assertions":0,"seed":1}' "$out/many_fail.jsonl" || fail 'M9 verify-many fail JSON missing debug boundary'
file_count M9_many_fail_xml "$out/many_fail.xml" '<testsuite ' 4
file_count M9_many_fail_xml "$out/many_fail.xml" 'suite="tests/feedback/helper_bad.goose" label="native">' 1

# M10: verify prefixes PASS lines and summaries with backend labels; reports
# retain both backends instead of overwriting the first.
run_status M10_verify 0 ./goose-test verify tests/feedback/counts.goose --jobs 2
must_grep M10_verify '[debug] PASS counts::test_plain'
must_grep M10_verify '[native] PASS counts::test_plain'
must_grep_count M10_verify 'passed, 0 failed, 0 skipped; 3 iterations; functions=2, assertions=4' 2
must_grep M10_verify '[debug] 4 passed'
must_grep M10_verify '[native] 4 passed'

# M11, M14: check validates native link and reports helper preflight once with
# the actionable generic signature; missing symbols fail with exit 3.
run_status M11_link_check 3 ./goose-test check tests/feedback/link_fail.goose
must_grep M11_link_check 'Native compile/link failed: tests/feedback/link_fail.goose (native)'
must_grep M11_link_check 'undefined reference to `gt_missing_symbol_for_link_check'
must_grep_count M11_link_check 'Native compile/link failed' 1
run_status M11_link_list 1 ./goose-test list tests/feedback/link_fail.goose
must_grep M11_link_list "unresolved reference to 'gt_missing_symbol_for_link_check'"
must_not_grep M11_link_list 'link_fail::test_link'
run_status M14_helper_bad 3 ./goose-test check tests/feedback/helper_bad.goose
must_grep M14_helper_bad 'helper helper at tests/feedback/helper_bad.goose:2 takes Test& and calls t.truth; make it generic in t: fn helper<T>(t: T&, ...)'
must_grep_count M14_helper_bad 'takes Test&' 1
run_status M14_helper_good 0 ./goose-test check tests/feedback/helper_good.goose

# M12, M17: skipped-only runs exit 4, opt-in exits, skip reasons name the env
# variable, and one game layout variable accepts newline-separated roots.
run_status M12_skip 4 ./goose-test run tests/feedback/env_gate.goose --debug --quiet
must_grep M12_skip 'SKIP env_gate::test_poe2_roots: PoE 2 external root checks: set PYPOE_TEST_POE2_CLIENT'
must_grep M12_skip '0 passed, 0 failed, 1 skipped; 0 iterations'
must_grep M12_skip 'UNRUN: no passing outcomes'
run_status M12_allow 0 ./goose-test run tests/feedback/env_gate.goose --debug --quiet --allow-skipped
must_grep M12_allow '0 passed, 0 failed, 1 skipped'
run_status M12_fail 1 ./goose-test run tests/feedback/env_gate.goose --debug --quiet --fail-on-skipped
must_grep M12_fail 'FAILED: skipped/pending outcomes are not allowed by --fail-on-skipped'
run_status M17_roots 0 env PYPOE_TEST_POE2_CLIENT=$'/tmp/poe2-a\n/tmp/poe2-b' ./goose-test run tests/feedback/env_gate.goose --native --quiet
must_grep M17_roots '1 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=1'

# M13: fixture_path/repo_root and runtime embed_fixture helpers. Goose only
# accepts embed_file with a string literal (demonstrated in the docs).
run_status M13_fixtures 0 ./goose-test run tests/feedback/fixtures.goose --native --quiet
must_grep M13_fixtures '1 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=13'

# M15: deterministic seed in failures, minimal non-monotone and multi-variable
# counterexamples, boundary/pair/string/byte helpers.
run_status M15_properties 0 ./goose-test run tests/feedback/properties.goose --native --quiet --seed 9
must_grep M15_properties '6 passed, 0 failed, 0 skipped; 30 iterations; functions=1, assertions=33'
must_grep M15_properties 'seed=9'
run_status M15_shrink 1 ./goose-test run tests/feedback/shrink_fail.goose --native --seed 1 --quiet
must_grep M15_shrink 'FAIL shrink_fail::test_int_range[seed=1,case=0]: shrink_fail.goose:3: --seed 1 --case 0: counterexample 13, shrunk to 1 (range 0..20)'
must_grep M15_shrink 'FAIL shrink_fail::test_int_pair[seed=1,case=4]: shrink_fail.goose:4: --seed 1 --case 4: counterexample (2, 1), shrunk to (2, 1)'
must_grep M15_shrink 'FAIL shrink_fail::test_bytes: shrink_fail.goose:5: failure: --seed 1: counterexample 8 bytes, shrunk to 1 bytes: !'
must_grep M15_shrink 'FAIL shrink_fail::test_custom_shrink: shrink_fail.goose:7: failure: --seed 1: counterexample 9, shrunk to 4'
for run in 1 2; do
    rc=0
    ./goose-test run tests/feedback/shrink_fail.goose --native --seed 1 --filter test_int_range >"$out/shrink$run.log" 2>/dev/null || rc=$?
    if (( rc != 1 )); then fail "M15 deterministic run $run: exit $rc"; fi
done
if ! diff -u "$out/shrink1.log" "$out/shrink2.log" >"$out/shrink.diff"; then fail 'M15: seed/case output is not deterministic'; fi
must_grep shrink1 '--seed 1 --case 0: counterexample 13, shrunk to 1'

# M16: docs paths and commands exist (full docs are also run manually).
for doc in README.md ../../../docs/plans/goose-test.md; do
    if [[ ! -f $doc ]]; then fail "M16: missing doc $doc"; fi
done
must_file_grep README.md 'raw_args'
must_file_grep README.md 'verify-many'
must_file_grep README.md 'list --rows'
must_file_grep ../../../docs/plans/goose-test.md 'verify-many'
must_file_grep ../../../docs/plans/goose-test.md 'embed_file takes a string literal'
must_file_grep ../../../docs/plans/goose-test.md 'PYPOE_TEST_POE2_CLIENT'

# m1: multiple cases tables share global row IDs while callbacks use local offsets.
run_status m1_cases 1 ./goose-test run tests/feedback/cases.goose --native
must_grep m1_cases 'PASS cases::test_two_tables[0]'
must_grep m1_cases 'FAIL cases::test_two_tables[1]'
must_grep m1_cases 'PASS cases::test_two_tables[2]'
must_grep m1_cases 'FAIL cases::test_two_tables[3]'
must_grep m1_cases '2 passed, 2 failed, 0 skipped; 4 iterations; functions=1, assertions=4'
run_status m1_case2 0 ./goose-test run tests/feedback/cases.goose --native --quiet --case 2
must_grep m1_case2 '1 passed, 0 failed, 0 skipped; 1 iterations'
run_status m1_case3 1 ./goose-test run tests/feedback/cases.goose --native --quiet --case 3
must_grep m1_case3 'FAIL cases::test_two_tables[3]: cases.goose:6: --seed 1 --case 3: row '\''3'\'': expected 0, got 1'

run_status no_list_approve 2 ./goose-test list tests/feedback/snapshot.goose --rows --approve
run_status no_check_approve 2 ./goose-test check tests/feedback/snapshot.goose --approve
# m2: snapshot approval flow; missing snapshot fails without writing, --approve
# creates/updates with visible diff and reports approvals.
rm -rf .cache/goose/feedback-snapshot .cache/goose/history/tests/feedback/snapshot.goose.*
run_status m2_missing 1 ./goose-test run tests/feedback/snapshot.goose --native --quiet --json "$out/snap_missing.jsonl"
must_grep m2_missing 'snapshot.goose:8: failure: cannot read snapshot: '
must_grep m2_missing '(expected file; actual 10 bytes new value\n) [snapshot review]'
if [[ -e .cache/goose/feedback-snapshot/snapshot.txt ]]; then fail 'm2: missing snapshot was written without --approve'; fi
run_status m2_create 0 ./goose-test run tests/feedback/snapshot.goose --native --quiet --approve --json "$out/snap_create.jsonl" --junit "$out/snap_create.xml"
must_grep m2_create 'SNAPSHOT CREATED '
grep -Fq '"approved":1' "$out/snap_create.jsonl" || fail 'm2 create JSON missing approved=1'
grep -Fq 'approved="1"' "$out/snap_create.xml" || fail 'm2 create JUnit missing approved=1'
[[ $(cat .cache/goose/feedback-snapshot/snapshot.txt) == 'new value' ]] || fail 'm2: created snapshot content mismatch'
grep -Fq 'suite tests/feedback/snapshot.goose label ' .cache/goose/history/tests/feedback/snapshot.goose.approved || fail 'm2: approval history missing suite/label'
grep -Fq '.cache/goose/feedback-snapshot/snapshot.txt' .cache/goose/history/tests/feedback/snapshot.goose.approved || fail 'm2: approval history missing snapshot path'
run_status m2_unchanged 0 ./goose-test run tests/feedback/snapshot.goose --native --quiet
must_grep m2_unchanged 'approved=0'
run_status m2_changed 1 env GT_SNAPSHOT_VALUE=$'changed value\n' ./goose-test run tests/feedback/snapshot.goose --native --quiet
must_grep m2_changed 'first difference at byte 0 (expected 10 bytes, got 14)'
[[ $(cat .cache/goose/feedback-snapshot/snapshot.txt) == 'new value' ]] || fail 'm2: snapshot overwritten without --approve'
run_status m2_update 0 env GT_SNAPSHOT_VALUE=$'changed value\n' ./goose-test run tests/feedback/snapshot.goose --native --quiet --approve
must_grep m2_update 'SNAPSHOT UPDATED '
must_grep m2_update 'first difference at byte 0 (expected 10 bytes, got 14)'
[[ $(cat .cache/goose/feedback-snapshot/snapshot.txt) == 'changed value' ]] || fail 'm2: approved snapshot content mismatch'
must_grep_count m2_update 'SNAPSHOT UPDATED' 1

# m4: approved early row exit; bare return still fails and names the row.
run_status m4_row_return 1 ./goose-test run tests/feedback/row_return.goose --native
must_grep m4_row_return 'PASS row_return::test_early[has%20space]'
must_grep m4_row_return "FAIL row_return::test_bare: incomplete callback: bare return escaped row 'early exit'; use t.row_return() or t.skip()"
run_status nested 0 ./goose-test verify tests/feedback/row_return.goose --filter nested --strict
must_grep_count nested '1 passed, 0 failed' 2
must_grep m4_row_return '2 passed, 1 failed, 0 skipped'
run_status m4_early 0 ./goose-test run tests/feedback/row_return.goose --native --quiet --filter test_early
must_grep m4_early '1 passed, 0 failed, 0 skipped'

# m5, m6: benchmark fixtures compile, benchmark tool exists, verify-many and
# quiet aggregate reporting are covered above.
run_status m5_rows 0 ./goose-test check bench/rows.goose
run_status m5_split 0 ./goose-test check bench/split.goose
if [[ ! -x tools/benchmark.sh ]]; then fail 'm6: tools/benchmark.sh is not executable'; fi
must_file_grep ../../../docs/plans/goose-test.md 'cold native build+run'
must_file_grep ../../../docs/plans/goose-test.md '4 functions, --jobs 4'

run_status strict_pending 1 ./goose-test verify tests/feedback/policy.goose --strict --jobs 2
must_grep_count strict_pending '1 passed, 5 failed, 0 skipped' 2
must_grep_count strict_pending 'unexpected pending' 10
run_status normal_pending 0 ./goose-test verify tests/feedback/policy.goose
must_grep_count normal_pending 'pending=5' 2

# m7: pending/xfail are separate outcomes and never counted as passed.
run_status m7_pending 4 ./goose-test run tests/feedback/pending.goose --debug --quiet --json "$out/pending.jsonl" --junit "$out/pending.xml"
must_grep m7_pending 'PENDING pending::test_pending: not ready'
must_grep m7_pending 'PENDING pending::test_xfail: pending: known bug (pending.goose:4: failure: expected 2, got 3)'
must_grep m7_pending '0 passed, 0 failed, 0 skipped; 0 iterations; functions=2, assertions=1, pending=2'
grep -Fq '"status":"pending"' "$out/pending.jsonl" || fail 'm7 JSON missing pending status'
grep -Fq '<skipped type="pending" message="not ready"/>' "$out/pending.xml" || fail 'm7 JUnit missing pending status'
if grep -Fq '"status":"pass"' "$out/pending.jsonl"; then fail 'm7 pending was counted as pass'; fi
run_status m7_allow 0 ./goose-test run tests/feedback/pending.goose --debug --quiet --allow-skipped
run_status m7_fail 1 ./goose-test run tests/feedback/pending.goose --debug --quiet --fail-on-skipped
must_grep m7_fail 'FAILED: skipped/pending outcomes are not allowed by --fail-on-skipped'
run_status m7_xpass 1 ./goose-test run tests/feedback/xpass.goose --debug --quiet
must_grep m7_xpass 'unexpected pass (XPASS): should fail'
run_status m7_project_skip 4 ../../goose-test run goose/tests/translation_cases.goose --native --filter test_decimal_format --quiet
must_grep m7_project_skip 'SKIP translation_cases::test_decimal_format: legacy --decimal-format mode; set PYPOE_DECIMAL_FORMAT=1'
run_status m7_project_pending 4 env PYPOE_DECIMAL_FORMAT=1 ../../goose-test run goose/tests/translation_cases.goose --native --filter test_decimal_format --quiet
must_grep m7_project_pending 'PENDING translation_cases::test_decimal_format: pending: legacy decimal-format expectation: current implementation produces 3 (translation_cases.goose:161: failure: expected 2, got 3)'
must_grep m7_project_pending '0 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=1, pending=1'
run_status m7_project_allow 0 env PYPOE_DECIMAL_FORMAT=1 ../../goose-test run goose/tests/translation_cases.goose --native --filter test_decimal_format --quiet --allow-skipped
must_grep m7_project_allow '0 passed, 0 failed, 0 skipped; 0 iterations; functions=1, assertions=1, pending=1'

run_status api 0 ./goose-test verify tests/feedback/api.goose --strict
must_grep_count api '3 passed, 0 failed' 2
run_status api_fail 1 ./goose-test verify tests/feedback/api_fail.goose
must_grep_count api_fail '0 passed, 9 failed' 2
must_grep_count api_fail 'duplicate at indices 0 and 2: 1' 2
must_grep_count api_fail 'missing occurrence at expected index 1' 2
must_grep_count api_fail 'expected present reference [required]' 2
run_status helper_sandbox 3 ./goose-test check tests/feedback/helper_sandbox.goose
must_grep helper_sandbox 'takes Test& and calls ctx.sandbox; make it generic in ctx'

if (( failures > 0 )); then
    echo "feedback: $failures check(s) failed" >&2
    exit 1
fi
echo 'feedback: all migration feedback checks passed'
