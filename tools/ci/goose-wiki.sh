#!/usr/bin/env bash
# Opt-in: use a complete PoE 2 cache, never a network source.
set -euo pipefail
root=${1:?provide the PoE 2 cache directory}
work=$(mktemp -d "$PWD/.cache/goose/wiki.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
export HOME="$work" XDG_CONFIG_HOME="$work/config" TMPDIR="$work"
compare() {
    local topic=$1
    shift
    local args=(--offline "$topic" export --quiet --data-dir "$root" "$@")
    .venv/bin/python -m pypoe "${args[@]}" --output-dir "$work/python"
    .cache/goose/pypoe "${args[@]}" --output-dir "$work/goose"
    diff -ru "$work/python" "$work/goose"
    rm -r "$work/python" "$work/goose"
    echo "$topic $*: identical"
}
compare ascendancy --all
compare ascendancy --all --format lua
compare module tags
compare module gemtags
gem=(--offline --quiet gem export --data-dir "$root")
.venv/bin/python -m pypoe "${gem[@]}" --id Metadata/Items/Gems/SkillGemUncut1 >"$work/uncut.wiki"
.cache/goose/pypoe "${gem[@]}" --id Metadata/Items/Gems/SkillGemUncut1 | cmp "$work/uncut.wiki" -
inspect=(--offline --quiet gem inspect --data-dir "$root" --id Metadata/Items/Gems/SkillGemUncut1
         --article "$work/uncut.wiki" --base-revision 42)
.venv/bin/python -m pypoe "${inspect[@]}" >"$work/inspect.json"
.cache/goose/pypoe "${inspect[@]}" | cmp "$work/inspect.json" -
echo "gem inspect: article, source and hashes identical"
.venv/bin/python -m pypoe "${gem[@]}" --all --output-dir "$work/gems" 2>"$work/py.err"
.cache/goose/pypoe "${gem[@]}" --all --output-dir "$work/native" 2>"$work/native.err"
diff -qr "$work/gems" "$work/native"
diff -u "$work/py.err" <(sed 's@/native/gems.json@/gems/gems.json@g' "$work/native.err")
PYPOE_GEM_FORMAT_PATHS="$(printf '%s\n' "$work"/native/*.wiki)" tools/goose-test run goose/tests/gem_format.test.goose --native --filter goose/tests/gem_format::roundtrip_paths
echo "gem export: uncut, public drafts, review summary and full audit identical"
audit=(--offline gem check --data-dir "$root" --baseline "$work/gems/gems.json" --fail-on-change)
for format in summary json; do
    .venv/bin/python -m pypoe "${audit[@]}" --format "$format" >"$work/py.check" 2>"$work/py.err"
    .cache/goose/pypoe "${audit[@]}" --format "$format" >"$work/native.check" 2>"$work/native.err"
    cmp "$work/py.check" "$work/native.check"
    diff -u "$work/py.err" "$work/native.err"
    echo "gem check $format: identical"
done
compare module ot
compare mod --rows 0 20
compare mod --rows 0 20 --format lua
compare module monster
compare module minimap
compare item --class-id Bow
compare item --class-id Bow --format lua
compare item --class-id LifeFlask --class-id ManaFlask
compare item --class-id LifeFlask --class-id ManaFlask --format lua
if [[ -n ${2:-} ]]; then
    root=$2
    compare map --kind series
    compare map --kind atlas
    compare map --kind atlas --series-id Necropolis
    compare map --all --series-id Necropolis
    compare map --all --series-id Faridun --format lua
    compare module ot --game 1
    compare mod --game 1 --rows 0 20
    compare mod --game 1 --rows 0 20 --format lua
    compare module monster --game 1
    compare module minimap --game 1
    compare module bestiary --game 1
    flasks=(--game 1 --class-id LifeFlask --class-id ManaFlask --class-id HybridFlask)
    compare item "${flasks[@]}"
    compare item "${flasks[@]}" --format lua
fi
