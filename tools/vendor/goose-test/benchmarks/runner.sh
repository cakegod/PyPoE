#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
if [[ -z ${GOOSE_BIN:-} ]]; then GOOSE_BIN=$("$root/tools/goose" compiler-path); fi
export GOOSE_BIN
outrel=".cache/goose/bench"
out="$root/$outrel"
mkdir -p "$out/suites" "$out/tmp"
runs=${BENCH_RUNS:-3}
cc -O2 benchmarks/time.c -o "$out/timeit"

timeit() {
    local label=$1 expected=$2
    shift 2
    local rc=0 ns mem
    "$out/timeit" "$out/time" "$@" >"$out/last.log" 2>"$out/last.err" || rc=$?
    read -r ns mem <"$out/time" || true
    printf '%-28s elapsed_ms=%s peak_kb=%s rc=%s\n' "$label" $((ns / 1000000)) "$mem" "$rc"
    if (( rc != expected )); then
        echo "unexpected exit code for $label: got $rc, expected $expected" >&2
        if [[ -s $out/last.err ]]; then cat "$out/last.err" >&2; fi
        exit 1
    fi
}

build_runner() {
    local suite=$1 name=$2 hash build
    ./goose-test check "$suite" >/dev/null
    hash=$(printf '%s' "$suite/parallel" | sha256sum)
    build="$root/.cache/goose/gt-${hash%% *}"
    GT_BUILD="$build" tools/goose build --cc "$root/tools/cc" "$build/main.goose" --offline -o "$out/$name" >/dev/null
}

make_scaling() {
    local n=$1 kind=$2 file="$out/suites/${2}_${1}.goose"
    case $kind in
        named) cat >"$file" <<EOF
import testing from "../../../../testing";
fn test_named(t: Test&) { for i in $n { t.named(str(i)) { t.truth(true); }; } }
EOF
            ;;
        indexed) cat >"$file" <<EOF
import testing from "../../../../testing";
fn test_indexed(t: Test&) { t.cases($n) { i => t.truth(true); }; }
EOF
            ;;
        generated) cat >"$file" <<EOF
import testing from "../../../../testing";
fn test_generated(t: Test&) { t.generated($n) { i => t.truth(true); }; }
EOF
            ;;
        failed) cat >"$file" <<EOF
import testing from "../../../../testing";
fn test_failures(t: Test&) { for i in $n { t.named(str(i)) { t.truth(i % 8 != 0); }; } }
EOF
            ;;
    esac
}

direct() {
    local label=$1 expected=$2
    shift 2
    local bin=$1 action=$2 filter=$3 seed=$4 selected=$5 jobs=$6 failed=$7 previous=$8 flags=$9
    local record="$out/record.$RANDOM.$RANDOM" tmp="$out/tmp/$RANDOM.$RANDOM"
    mkdir -p "$tmp"
    local rc=0 ns mem
    "$out/timeit" "$out/time" env GOOSE_TEST_TMP="$tmp" "$bin" \
        "$action" "$filter" "$seed" "$selected" "$jobs" "" "" "$record" "$failed" "$previous" " $flags " \
        >"$out/last.log" 2>"$out/last.err" || rc=$?
    read -r ns mem <"$out/time" || true
    printf '%-28s elapsed_ms=%s peak_kb=%s rc=%s\n' "$label" $((ns / 1000000)) "$mem" "$rc"
    rm -rf "$tmp"
    if (( rc != expected )); then
        echo "unexpected exit code for $label: got $rc, expected $expected" >&2
        if [[ -s $out/last.err ]]; then cat "$out/last.err" >&2; fi
        exit 1
    fi
}

echo "runner scaling (quiet, direct native binary, runs=$runs)"
for n in 2000 4000 8000; do
    for kind in named indexed generated; do
        make_scaling "$n" "$kind"
        suite="$outrel/suites/${kind}_${n}.goose"
        build_runner "$suite" "runner_${kind}_${n}"
        for run in $(seq "$runs"); do
            direct "${kind}_${n}_$run" 0 "$out/runner_${kind}_${n}" run "" 1 -1 1 0 "" "--quiet"
        done
        grep -q 'failed, 0 skipped' "$out/last.log"
    done
    make_scaling "$n" failed
    suite="$outrel/suites/failed_${n}.goose"
    build_runner "$suite" "runner_failed_${n}"
    record="$out/failed_${n}.record"
    tmp="$out/tmp/failed_${n}"
    mkdir -p "$tmp"
    rc=0
    env GOOSE_TEST_TMP="$tmp" "$out/runner_failed_${n}" run "" 1 -1 1 "" "" "$record" 0 "" " --quiet " \
        >"$out/last.log" 2>"$out/last.err" || rc=$?
    [[ $rc == 1 ]] || { echo "failed suite must exit 1" >&2; exit 1; }
    history="$out/failed_${n}.history"
    { echo; awk '$1=="fail"{print $2}' "$record" | sort -u; } >"$history"
    for run in $(seq "$runs"); do
        direct "failed_replay_${n}_$run" 1 "$out/runner_failed_${n}" run "" 1 -1 1 1 "$history" "--quiet"
    done
    [[ $(grep -c '^FAIL ' "$out/last.log") == $((n / 8)) ]] || { echo "failed replay count" >&2; exit 1; }
done

echo "worker success and crash loads (direct native binary, jobs=2, runs=$runs)"
generate_workers() {
    local kind=$1 file="$out/suites/workers_${kind}.goose"
    {
        echo 'import testing from "../../../../testing";'
        echo 'import std;'
        for i in $(seq 0 255); do
            if [[ $kind == crash ]] && (( i % 4 == 0 )); then
                echo "fn test_$i(t: Test&) { abort(\"contained\"); }"
            else
                echo "fn test_$i(t: Test&) { t.generated(1000) { j => t.truth(j >= 0); }; }"
            fi
        done
    } >"$file"
}
for kind in success crash; do
    generate_workers "$kind"
    suite="$outrel/suites/workers_${kind}.goose"
    build_runner "$suite" "runner_workers_${kind}"
    expected=0
    if [[ $kind == crash ]]; then expected=1; fi
    for run in $(seq "$runs"); do
        direct "workers_${kind}_$run" "$expected" "$out/runner_workers_${kind}" run "" 1 -1 2 0 "" "--quiet"
    done
    if [[ $kind == success ]]; then
        grep -q '256 passed, 0 failed' "$out/last.log"
    else
        grep -q '192 passed, 64 failed' "$out/last.log"
    fi
done

echo "cold and warm builds (goose-test native/debug, runs=$runs)"
buildrel=".cache/goose/build-$$"
builddir="$root/$buildrel"
trap 'rm -rf "$builddir"' EXIT
mkdir -p "$builddir"
cat >"$builddir/sample.goose" <<'EOF'
import testing from "../../../testing";
fn test_sample(t: Test&) { t.generated(100) { i => t.truth(i >= 0); }; }
EOF
native_gt="$root/.cache/goose/gt-$(printf '%s' "$buildrel/sample.goose/parallel" | sha256sum | cut -d' ' -f1)"
debug_gt="$root/.cache/goose/gt-$(printf '%s' "$buildrel/sample.goose/serial" | sha256sum | cut -d' ' -f1)"
for run in $(seq "$runs"); do
    rm -rf "$native_gt" "$debug_gt" .cache/goose/discover-*
    timeit "build_native_cold_$run" 0 ./goose-test run "$buildrel/sample.goose" --native --quiet
    timeit "build_native_warm_$run" 0 ./goose-test run "$buildrel/sample.goose" --native --quiet
    timeit "build_debug_cold_$run" 0 ./goose-test run "$buildrel/sample.goose" --debug --quiet
    timeit "build_debug_warm_$run" 0 ./goose-test run "$buildrel/sample.goose" --debug --quiet
done

project=$(cd "$root/../../.." && pwd)
if [[ -f $project/goose/tests/description.goose && -x $project/tools/goose-test ]]; then
    echo "real project suite (goose-test verify description.goose, jobs=2, runs=$runs)"
    (cd "$project" && tools/goose-test verify goose/tests/description.goose --jobs 2 --quiet >/dev/null)
    for run in $(seq "$runs"); do
        timeit "project_description_$run" 0 bash -c 'cd "$1" && exec tools/goose-test verify goose/tests/description.goose --jobs 2 --quiet' _ "$project"
        [[ $(grep -c ', 0 failed, 0 skipped;' "$out/last.log") == 2 ]] || { echo "project suite result" >&2; exit 1; }
    done
else
    echo "real project suite not found under $project; skipped"
fi

echo "large JSON and binary failures"
tools/goose build benchmarks/failures.goose --offline -o "$out/failures" >/dev/null
for mode in json bytes; do
    for run in $(seq "$runs"); do
        timeit "fail_${mode}_$run" 0 "$out/failures" "$mode"
    done
    grep -q 'message_bytes=' "$out/last.log"
done

echo "tiny process output and capture limits"
tools/goose build benchmarks/process.goose --offline -o "$out/process" >/dev/null
for mode in default small; do
    for run in $(seq "$runs"); do
        timeit "process_${mode}_$run" 0 "$out/process" "$mode"
    done
    grep -q 'message_bytes=0' "$out/last.log"
done
