#!/usr/bin/env bash
# Fetch a read-only PoE 2 snapshot or replay saved batches through Goose.
set -euo pipefail
cd "$(dirname "$0")/../.."
if (( $# < 2 )); then echo 'usage: goose-wiki-review.sh CLIENT SNAPSHOT_DIR [TITLE ...] (omit titles for offline replay)' >&2; exit 2; fi
root=$(realpath "$1"); dir=$(realpath -m "$2"); shift 2
mkdir -p .cache/goose
if (( $# )); then mkdir "$dir"; else test -d "$dir"; fi
work=$(mktemp -d .cache/goose/wiki.XXXXXXXX)
echo "Review: $work"
tools/goose build goose/bench/wiki_snapshot.goose --offline -o "$work/snapshot"
if [[ -n ${PYPOE_GOOSE_BIN:-} ]]; then ln -s "$(realpath "$PYPOE_GOOSE_BIN")" "$work/pypoe"; else tools/goose build goose/main.goose --offline -o "$work/pypoe"; fi
if (( $# )); then
    n=0
    while (( $# )); do
        titles=()
        while (( $# && ${#titles[@]} < 10 )); do
            [[ $1 && $1 != *'|'* && ! $1 =~ [[:cntrl:]] ]] || exit 2
            titles+=("$1"); shift
        done
        (( n == 0 )) || sleep 2
        curl --fail --silent --show-error --max-time 60 --retry 2 --retry-delay 5 --max-filesize 33554432 \
            -A 'PyPoE-C/1.0 read-only draft comparison' -G https://www.poe2wiki.net/api.php \
            -d 'action=query&format=json&formatversion=2&maxlag=5&prop=revisions&rvslots=main' \
            --data-urlencode 'rvprop=ids|content' --data-urlencode "titles=$(IFS='|'; printf '%s' "${titles[*]}")" >"$dir/$n.tmp"
        "$work/snapshot" "$dir/$n.tmp" "$work" >>"$work/pages.tsv"
        mv "$dir/$n.tmp" "$dir/$n.json"; ((++n))
    done
else
    for batch in "$dir"/*.json; do "$work/snapshot" "$batch" "$work" >>"$work/pages.tsv"; done
fi
failed=0
while IFS=$'\t' read -r title rev id; do
    if [[ -z $id ]]; then printf '%s\t%s\n' "$title" "$rev" >>"$work/unmatched.tsv"; continue; fi
    if ! "$work/pypoe" --offline --quiet gem inspect --data-dir "$root" --id "$id" \
        --article "$work/$rev.wiki" --base-revision "$rev" >"$work/$rev.tmp" 2>"$work/$rev.log"; then
        printf '%s\t%s\n' "$title" "$rev" >>"$work/failed.tsv"; failed=1; continue
    fi
    mv "$work/$rev.tmp" "$work/$rev.json"
done <"$work/pages.tsv"
exit "$failed"
