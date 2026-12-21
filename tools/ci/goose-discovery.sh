#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d "$PWD/.cache/goose/discovery.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
export HOME="$work" TMPDIR="$work" XDG_CONFIG_HOME="$work/config"
root="$work/1.0.0.2.8"
.venv/bin/python - "$root" <<'PY'
import sys
from pathlib import Path
from tests.integration.conftest import _table_writer
from tests.integration.fixtures import pin_loose_tables
root = Path(sys.argv[1])
table = _table_writer(root / 'Data/Balance')
table('ItemClasses', 'QQ134x', ('Relic', 'Relics'), ('UncutSkillGemStackable', 'Uncut Skill Gems'))
table('SkillGems', '')
(root / 'Data/Balance/French').mkdir()
for folder, item, gem in [('', 'Urn Relic', 'Uncut Skill Gem'), ('French/', "Relique d'urne", 'Gemme brute')]:
    table(folder + 'BaseItemTypes', 'QQ8xiiQQiQ8x297x',
          ('Metadata/Items/Test/Urn', 0, 1, 2, item, 'Metadata/Test', 1, 0xFEFEFEFEFEFEFEFE),
          ('Metadata/Items/Test/Gem', 1, 1, 1, gem, 'Metadata/Test', 1, 0xFEFEFEFEFEFEFEFE))
pin_loose_tables(root)
PY
for resource in item gem; do
    for lang in English French; do
        args=(--offline "$resource" find --language "$lang" --data-dir "$root")
        .venv/bin/python -m pypoe "${args[@]}" >"$work/ref"
        .cache/goose/pypoe "${args[@]}" >"$work/out"
        test -s "$work/ref"
        diff -u "$work/ref" "$work/out"
    done
done
truncate -s 11 "$root/Data/Balance/BaseItemTypes.datc64"
if .cache/goose/pypoe --offline item find --data-dir "$root" >"$work/out" 2>"$work/err"; then exit 1; fi
test ! -s "$work/out"
grep -q 'Unexpected DAT layout' "$work/err"
