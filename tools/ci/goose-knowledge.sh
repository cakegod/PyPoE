#!/usr/bin/env bash
# One loose DAT with an Id. No game installation, network or Python fixtures.
set -euo pipefail
exe=$(realpath "${1:-.cache/goose/pypoe}")
work=$(mktemp -d .cache/goose/knowledge.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
store="$work/knowledge"
source_dir="$work/loose/Data/Balance"
mkdir -p "$source_dir"
table=AreaTransitionAnimationTypes
input="$source_dir/$table.datc64"
fixture() {
    printf '\001\0\0\0\010\0\0\0\0\0\0\0\273\273\273\273\273\273\273\273%s\0\0\0\0\0' "$1" >"$input"
}
kg() { "$exe" knowledge "$1" "$store" "${@:2}"; }
reject() { if "$@" >"$work/error" 2>&1; then echo "Unexpected success: $*" >&2; exit 1; fi; }
client=(2 1.0.1.2.2 "$work/loose")
fixture A
kg build "${client[@]}"
old=$(cat "$store/pypoe-current")
# Readers do not compete for the writer lock.
(
    flock -n 9
    reject kg refresh "${client[@]}"
    reject kg activate "$old"
    kg inspect "$table.dat:A"
) 9<"$store"
kg verify
kg refresh "${client[@]}" >"$work/refresh"
grep -q '^unchanged' "$work/refresh"
fixture B
kg refresh "${client[@]}"
new=$(cat "$store/pypoe-current")
[[ $new != "$old" ]]
kg build "${client[@]}"
[[ $(cat "$store/pypoe-current") == "$new" ]]
printf 'truncated' >"$input"
reject kg refresh "${client[@]}"
[[ $(cat "$store/pypoe-current") == "$new" ]]
rm -- "$input"
reject kg refresh "${client[@]}"
kg inspect "$table.dat:A" --at "$old"
kg json "$table.dat:B" >"$work/record"
grep -q '"id":"B"' "$work/record"
reject kg inspect "$table.dat:A"
reject kg history "$table.dat:#0" "$old" "$new"
reject kg verify --at ../escape
# Damage only the new source block, leaving the old generation intact.
block=$(awk -F '\t' -v table="$table.dat" '$1=="table" && $2==table {print $7}' "$store/$new")
[[ $block =~ ^[0-9a-f]{64}$ ]]
printf 'broken' >"$store/$block"
reject kg verify
kg activate "$old"
reject kg activate "$new"
[[ $(cat "$store/pypoe-current") == "$old" ]]
kg verify
