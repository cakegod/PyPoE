#!/usr/bin/env bash
# Package the base native Linux CLI, then test what was actually archived.
set -euo pipefail
export LC_ALL=C
root=$(cd "$(dirname "$0")/../.." && pwd -P)
cache="$root/.cache/goose"
binary="$cache/pypoe"
archive="$cache/pypoe-linux-x86_64.tar.gz"
[[ $(uname -sm) == 'Linux x86_64' && -x $binary ]]
scratch=$(mktemp -d "$cache/package.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
name=pypoe-linux-x86_64
mkdir -p "$scratch/stage/$name" "$scratch/unpacked" "$scratch/home"
install -m 755 "$binary" "$scratch/stage/$name/pypoe"
install -m 644 "$root/LICENSE" "$scratch/stage/$name/LICENSE"
readelf -d "$binary" | sed -n 's/^.*(NEEDED).*\[\([^]]*\)\].*$/\1/p' | sort -u > "$scratch/stage/$name/runtime-libraries.txt"
test -s "$scratch/stage/$name/runtime-libraries.txt"
tar --sort=name --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 --numeric-owner \
    -C "$scratch/stage" -cf - "$name" | gzip -n > "$scratch/new.tar.gz"
tar -xzf "$scratch/new.tar.gz" -C "$scratch/unpacked"
exe="$scratch/unpacked/$name/pypoe"
cmp "$binary" "$exe"
# Use neither the checkout as cwd nor its interpreter, tools, or user profile.
(cd / && env -i HOME="$scratch/home" PATH='' "$exe" --offline unique find hail) > "$scratch/output"
printf 'Spinehail\nWidowhail\n' | cmp - "$scratch/output"
mv -- "$scratch/new.tar.gz" "$archive"
sha256sum "$archive"
