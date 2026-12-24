#!/usr/bin/env bash
set -euo pipefail
app=$PWD/.cache/goose/pypoe
work=$(mktemp -d "$PWD/.cache/goose/download.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
cc -shared -fPIC -Wall -Wextra -Werror goose/tests/support/offline_cdn.c -ldl -o "$work/cdn.so"
# Existing replay blobs 531 and 519: two indexed tables, one empty DAT.
source_dir=$work/Bundles2
mkdir "$source_dir"
sed -n '532p' goose/tests/fixtures/replay/files.b64 | base64 -d >"$source_dir/_.index.bin"
sed -n '520p' goose/tests/fixtures/replay/files.b64 | base64 -d >"$source_dir/test.bundle.bin"
cd "$work"
run() { LD_PRELOAD="$work/cdn.so" FIXTURES="$work" "$app" "$@"; }
reject() { if run "$@"; then echo "Unexpected success: $*" >&2; exit 1; fi; }
for game in 1 2; do
    cache=cache$game
    root=$cache/0.0.0
    args=(--patch 0.0.0 --game "$game" --cache-dir "$cache")
    run bundle-worker "$game" 0.0.0 test.bundle.bin "art$game"
    cmp Bundles2/test.bundle.bin "art$game"
    reject bundle-worker "$game" 0.0.0 test.bundle.bin "art$game"
    reject bundle-worker "$game" 0.0.0 ../test.bundle.bin unsafe
    reject build download --game "$game" --patch 0.0.0 --cache-dir "resume$game"
    run build download "${args[@]}" --table ItemClasses
    run build verify "${args[@]}" --table itemclasses
    reject build verify "${args[@]}"
    reject build download "${args[@]}"
    mv Bundles2/test.bundle.bin saved
    mv Bundles2/_.index.bin index
    cp saved Bundles2/stats.bundle.bin
    run build download --game "$game" --patch 0.0.0 --cache-dir "resume$game"
    run build verify --game "$game" --patch 0.0.0 --cache-dir "resume$game"
    run build download "${args[@]}"
    run build verify "${args[@]}"
    echo bad >"$root/Bundles2/stats.bundle.bin"
    reject build verify "${args[@]}"
    run build download "${args[@]}"
    mv index Bundles2/_.index.bin
    mv saved Bundles2/test.bundle.bin
    echo truncated >Bundles2/stats.bundle.bin
    reject build download "${args[@]}" --force
    run build verify "${args[@]}"
    rm Bundles2/stats.bundle.bin
done
