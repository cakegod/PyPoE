#!/usr/bin/env bash
# Score the checked-out prediction rules against complete offline PoE 2 drafts.
set -euo pipefail
mode=--sources
if [[ ${1:-} == --explore ]]; then mode=--entities; shift; fi
if [[ $# != 4 ]]; then echo 'usage: goose-patch.sh [--explore] OLD_PATCH OLD_ROOT NEW_PATCH NEW_ROOT' >&2; exit 2; fi
old=$(realpath "$2"); new=$(realpath "$4")
mkdir -p .cache/goose
out=$(mktemp -d "$PWD/.cache/goose/patch.XXXXXXXX")
echo "Reports: $out"
export HOME="$out" XDG_CONFIG_HOME="$out/config" TMPDIR="$out" LC_ALL=C
if [[ -n $(git status --porcelain --untracked-files=normal) ]]; then echo 'Use a clean checkout for a reproducible baseline.' >&2; exit 1; fi
git rev-parse HEAD > "$out/revision"
tools/goose build goose/bench/dat_profile.goose --offline -o "$out/profile"
tools/goose build goose/bench/item_diff.goose --offline -o "$out/compare"
tools/goose build goose/bench/export_audit.goose --offline -o "$out/audit"
tools/goose build goose/bench/gem_semantics.goose --offline -o "$out/semantics"
tools/goose build goose/bench/passives.goose --offline -o "$out/passives"
tools/goose build goose/bench/patch_report.goose --offline -o "$out/report"
tools/goose build goose/main.goose --offline -o "$out/pypoe"
"$out/profile" 2 "$3" "$new" diff "$1" "$old" > "$out/predictions.tsv"
for side in old new; do
    args=(--offline --quiet)
    root=${!side}
    patch=$1; if [[ $side == new ]]; then patch=$3; fi
    for kind in item mod; do
        "$out/pypoe" "${args[@]}" "$kind" export --data-dir "$root" --all > "$out/$side.$kind"
    done
    "$out/passives" "$patch" "$root" "$out/$side.passive"
    "$out/pypoe" "${args[@]}" gem export --data-dir "$root" --all --output-dir "$out/$side.gems"
    awk 'FNR==1 && NR>1 {print ""} {print}' "$out/$side.gems/"*.wiki > "$out/$side.gem"
    "$out/audit" "$patch" "$root" "$out/$side.item" "$out/$side.mod" "$out/$side.passive" "$out/$side.gem" > "$out/$side.audit.tsv"
    "$out/semantics" "$patch" "$root" "$out/$side.gem" "$mode" "$out/$side.passive" "$out/$side.mod" "$out/$side.item" > "$out/$side.semantic.tsv"
    tail -1 "$out/$side.semantic.tsv"
    grep -E '^(audit|coverage)_summary' "$out/$side.audit.tsv"
done
for kind in item mod passive gem; do
    "$out/compare" "$out/predictions.tsv" "$out/old.$kind" "$out/new.$kind" "$kind" > "$out/$kind.tsv"
    printf '%s\t' "$kind"; tail -1 "$out/$kind.tsv"
done
"$out/report" "$1" "$3" "$out/item.tsv" "$out/mod.tsv" "$out/passive.tsv" "$out/gem.tsv" "$out/predictions.tsv" "$out/new.audit.tsv" "$out/new.semantic.tsv" > "$out/review.tmp"
mv "$out/review.tmp" "$out/review.html"
echo "Editor report: $out/review.html"
if [[ $mode == --entities ]]; then
    tools/goose build goose/bench/explore.goose --offline -o "$out/explore"
    articles=- prose=-
    if [[ -n ${WIKI_SNAPSHOTS:-} ]]; then
        tools/goose build goose/bench/catalogue.goose --offline -o "$out/catalogue"
        "$out/catalogue" "$3" "$out/new.gem" "$out/wiki" "$out/old.gem" "$WIKI_SNAPSHOTS"/*.json
        articles="$out/wiki.articles.tsv" prose="$out/wiki.prose.tsv"
    elif [[ -n ${VERSION_SNAPSHOT:-} ]]; then
        echo 'VERSION_SNAPSHOT requires WIKI_SNAPSHOTS' >&2; exit 2
    fi
    "$out/explore" "$1" "$out/old.gem.facts.tsv" "$3" "$out/new.gem.facts.tsv" "$out/graph" "$articles" "${VERSION_SNAPSHOT:--}" "${SUPPORT_OBSERVATIONS:--}" "$prose" "$out/old.gem.suggestions.tsv" "$out/new.gem.suggestions.tsv"
    echo "Relationship explorer: $out/graph.html"
fi
