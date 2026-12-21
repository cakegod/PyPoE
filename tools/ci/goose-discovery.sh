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
# Native selection must not write a partial wiki draft before rendering is ported.
.cache/goose/pypoe --offline start item urne --language French --data-dir "$root" </dev/null >"$work/out" 2>"$work/guide"
test ! -s "$work/out"
grep -Fq "Selected Relique d'urne" "$work/guide"
grep -Fq "python -m pypoe --offline item export" "$work/guide"
printf "3\nUncut\n" | .cache/goose/pypoe --offline start --data-dir "$root" >"$work/out" 2>"$work/guide"
grep -Fq "Selected Uncut Skill Gem" "$work/guide"
# Offline settings and archive tests
printf '[Config]\npoe2_data_dir = "%s"\nlanguage = French\n' "$root" > "$work/game.conf"
check() {
    .venv/bin/python -m pypoe --offline "$@" >"$work/ref"
    .cache/goose/pypoe --offline "$@" >"$work/out"
    diff -u "$work/ref" "$work/out"
}
check item find --help
check gem find --help
check --config "$work/game.conf" item find urne
check --config "$work/game.conf" gem find --language English
check gem find --data-dir "$root" --language french
PYPOE2_DATA_DIR="$root" check item find urn
.venv/bin/python - "$work" <<'PY'
import sys
from pathlib import Path
from tests.unit.game.storage.examples import make_archive, make_raw_index
from tests.integration.fixtures import bundle
root = Path(sys.argv[1])
for version in (2, 4):
    target = root / str(version)
    target.mkdir()
    payload = b'from GGPK'
    index = bundle(make_raw_index([(0xA6871C8FFA4A0449, 3, len(payload))]))
    tree = {'Bundles2': {'_.index.bin': index, 'test.bundle.bin': bundle(b'pad' + payload)}}
    (target / 'Content.ggpk').write_bytes(make_archive(tree, version))
PY
for version in 2 4; do
    test "$(.cache/goose/storage "$work/$version" Data/ItemClasses.datc64)" = 'from GGPK'
done
mkdir -p "$HOME/.local/share/Steam/steamapps" "$work/other drive/steamapps/common"
printf '"path" "%s"\n' "$work/other drive" > "$HOME/.local/share/Steam/steamapps/libraryfolders.vdf"
ln -s "$root" "$work/other drive/steamapps/common/Path of Exile 2"
.cache/goose/pypoe --offline item find urn >"$work/out"
grep -Fxq "Urn Relic" "$work/out"
truncate -s 11 "$root/Data/Balance/BaseItemTypes.datc64"
if .cache/goose/pypoe --offline item find --data-dir "$root" >"$work/out" 2>"$work/err"; then exit 1; fi
test ! -s "$work/out"
grep -q 'Unexpected DAT layout' "$work/err"
