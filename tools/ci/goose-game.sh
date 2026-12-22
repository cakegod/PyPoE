#!/usr/bin/env bash
# Optional real-data comparison. Pass extracted cache roots, never download game files.
set -euo pipefail
work=$(mktemp -d .cache/goose/compare.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
for game in 1 2; do
    root=${!game}
    prefix=Data
    if [[ $game == 2 ]]; then prefix=Data/Balance; fi
    for table in ItemClasses BaseItemTypes; do
        path="$prefix/$table.datc64"
        .venv/bin/python - "$root" "$path" >"$work/ref" <<'PY'
import sys
from pypoe.game.storage.filesystem import FileSystem
sys.stdout.buffer.write(FileSystem(sys.argv[1]).get_file(sys.argv[2]))
PY
        .cache/goose/storage "$root" "$path" >"$work/native"
        cmp "$work/ref" "$work/native"
        echo "PoE $game: $path matches"
    done
done
for resource in item gem; do
    .venv/bin/python -m pypoe --offline "$resource" find --data-dir "$2" >"$work/ref"
    .cache/goose/pypoe --offline "$resource" find --data-dir "$2" >"$work/native"
    diff -u "$work/ref" "$work/native"
    echo "$resource catalogue matches"
done
