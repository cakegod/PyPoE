#!/usr/bin/env bash
# Exercise the project wrapper's precise fallback guard, not the vendor runner.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
mkdir -p .cache/goose/tmp
scratch=$(mktemp -d "$root/.cache/goose/tmp/link-fallback-test.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
export GT_BUILD="$scratch" GOOSE_BIN="$scratch/compiler" GT_LABEL=debug
printf '%s\n' 'namespace goose_test_runner;' 'import main from "../goose";' >"$scratch/main.goose"
cat >"$GOOSE_BIN" <<'COMPILER'
#!/usr/bin/env bash
set -euo pipefail
case $1 in
    run)
        case $SCENARIO in
            success) echo 'JIT passed'; echo 'JIT diagnostic' >&2; exit 0;;
            other) echo 'unrelated compiler failure' >&2; exit 1;;
            bare) echo "tcc: error: link symbol 'exit' defined twice" >&2; exit 1;;
            partial) echo 'test already ran';;
            recorded) : >"${13}";;
        esac
        echo 'libtcc: compiling the generated C failed' >&2
        echo "tcc: error: link symbol 'exit' defined twice" >&2
        if [[ $SCENARIO == different-status ]]; then exit 2; fi
        exit 1;;
    build)
        if [[ $SCENARIO == failing-build ]]; then exit 3; fi
        [[ $2 == "$GT_BUILD/main.goose" && $3 == --offline && $4 == --debug && $5 == -O0 && $6 == -o && $# == 7 ]]
        cat >"$7" <<'RUNNER'
#!/usr/bin/env bash
set -euo pipefail
[[ $GT_LABEL == checked-native && $1 == verify && ${11} == flags && ${12} == suite-argument ]]
[[ $# == 12 ]]
if [[ $SCENARIO == failing-test ]]; then
    printf 'checked-native failed\n'
    printf 'complete 1\n' >"$8"
    exit 1
fi
printf 'checked-native passed\n'
printf 'complete 0\n' >"$8"
RUNNER
        chmod +x "$7";;
    *) exit 99;;
esac
COMPILER
chmod +x "$GOOSE_BIN"
run() {
    local expected=$1 scenario=$2 rc=0
    rm -f "$scratch/record"
    SCENARIO=$scenario tools/goose run "$GT_BUILD/main.goose" --offline --debug -- verify filter 1 -1 1 '' '' "$scratch/record" '' previous flags suite-argument >"$scratch/out" 2>"$scratch/err" || rc=$?
    [[ $rc == "$expected" ]]
}
run 0 success
grep -Fxq 'JIT passed' "$scratch/out"
grep -Fxq 'JIT diagnostic' "$scratch/err"
! grep -q 'checked-native' "$scratch/err"
run 0 duplicate
grep -Fxq 'checked-native passed' "$scratch/out"
grep -Fxq 'complete 0' "$scratch/record"
grep -Fxq 'TinyCC duplicate exit: running checked-native (--debug -O0), not JIT' "$scratch/err"
run 1 failing-test
grep -Fxq 'checked-native failed' "$scratch/out"
grep -Fxq 'complete 1' "$scratch/record"
run 3 failing-build
[[ ! -e $scratch/record ]]
for scenario in other bare partial recorded; do
    run 1 "$scenario"
    ! grep -q 'checked-native' "$scratch/err"
done
run 2 different-status
! grep -q 'checked-native' "$scratch/err"
printf '%s\n' 'namespace goose_test_runner;' 'import game from "../game";' >"$scratch/main.goose"
run 1 duplicate
! grep -q 'checked-native' "$scratch/err"
echo 'Goose link fallback guards passed'
