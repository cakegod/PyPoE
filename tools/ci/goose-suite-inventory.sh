#!/usr/bin/env bash
# Strict project inventory. The framework's native lexer finds functions; this
# guard makes an unregistered directory or emptied suite fail CI rather than vanish.
set -euo pipefail
export LC_ALL=C
tools_dir=$(cd "$(dirname "$0")/.." && pwd -P)
fail() { printf 'goose-test suites: %s\n' "$*" >&2; exit 1; }
[[ $# == 0 ]] || fail 'usage: tools/goose-test suites'
[[ -d goose && -f goose-test.conf ]] || fail 'expected a checkout with goose/ and goose-test.conf'
declare -A configured=() owners=() observed=()
while IFS='=' read -r key value; do
    [[ $key != path ]] || configured["${value#./}"]=1
done < goose-test.conf
# A suite is a direct *.goose child of tests/. Its fixtures/support are not
# standalone suites. find does not follow directory symlinks.
roots=$(find goose -type d -name '.*' -prune -o -type d -name tests -print -prune | sort)
files=()
shopt -s nullglob
while IFS= read -r dir; do
    [[ -n $dir ]] || continue
    paths=("$dir"/*.goose)
    (("${#paths[@]}")) || continue
    [[ ${configured[$dir]:-} == 1 ]] || fail "register path=$dir in goose-test.conf"
    for file in "${paths[@]}"; do
        name=${file##*/}; name=${name%.goose}
        [[ ! ${owners[$name]+seen} ]] || fail "duplicate suite name: $file and ${owners[$name]}"
        owners[$name]=$file; files+=("$file")
    done
    unset 'configured[$dir]'
done <<< "$roots"
(("${#files[@]}")) || fail 'no suites found'
(("${#configured[@]}" == 0)) || fail "configured path has no discoverable suites: ${!configured[*]}"
index=$("$tools_dir/vendor/goose-test/goose-test" --list)
while IFS= read -r case_id; do
    name=${case_id%%::*}
    [[ -n $name && ${owners[$name]+seen} ]] || fail "unexpected test from native index: $case_id"
    observed[$name]=1
done <<< "$index"
for name in "${!owners[@]}"; do
    [[ ${observed[$name]+seen} ]] || fail "no top-level test function in ${owners[$name]}"
done
printf '%s\n' "${files[@]}" | sort
