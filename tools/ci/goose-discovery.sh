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
(root / "Metadata").mkdir()
(root / "Metadata/Test.it").write_text('version 1\nextends "nothing"\nBase\n{\n tag = "test"\n}\n', encoding="utf-16")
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
# EOF cancels before rendering. Printing and saving must use the same local draft.
.cache/goose/pypoe --offline start item urne --language French --data-dir "$root" </dev/null >"$work/out" 2>"$work/guide"
test ! -s "$work/out"
grep -Fq "Selected Relique d'urne" "$work/guide"
grep -Fq "Cancelled. No draft saved." "$work/guide"
item=(.cache/goose/pypoe --offline start item urne --language French --data-dir "$root")
printf '%s\n' - | "${item[@]}" >"$work/out" 2>"$work/guide"
grep -Fxq "|name = Relique d'urne" "$work/out"
grep -Fxq '|tags = test' "$work/out"
printf '%s\n' "$work/out" "$work/new.wiki" | "${item[@]}" 2>"$work/guide"
grep -Fq 'already exists' "$work/guide"
cmp "$work/out" "$work/new.wiki"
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
check gem export --help
check gem inspect --help
check gem check --help
check --config "$work/game.conf" item find urne
check --config "$work/game.conf" gem find --language English
check gem find --data-dir "$root" --language french
PYPOE2_DATA_DIR="$root" check item find urn
.venv/bin/python - "$work" <<'PY'
import sys
from pathlib import Path
from tests.unit.game.storage.examples import make_archive, make_raw_index
from tests.integration.fixtures import bundle
import struct
root = Path(sys.argv[1])
# Split a file record across chunks and read a slice spanning two partial chunks
# and a complete one. The last duplicate wins.
def chunks(data):
    blocks = [bundle(data[i:i+256])[64:] for i in range(0, len(data), 256)]
    header = bytearray(bundle(b'x')[:60])
    struct.pack_into('<Q', header, 20, len(data))
    struct.pack_into('<II', header, 36, len(blocks), 256)
    return header + b''.join(struct.pack('<I', len(b)) for b in blocks) + b''.join(blocks)
folder = root / 'split' / 'Bundles2'
folder.mkdir(parents=True)
key = 0xA6871C8FFA4A0449
entries = [(key, 0, 3)] + [(n, 0, 1) for n in range(10)] + [(key, 251, 265)]
(folder / '_.index.bin').write_bytes(chunks(make_raw_index(entries)))
(folder / 'test.bundle.bin').write_bytes(chunks(b'x'*251 + b'a'*265 + b'z'*5))
for version in (2, 4):
    target = root / str(version)
    target.mkdir()
    payload = b'from GGPK'
    index = bundle(make_raw_index([(0xA6871C8FFA4A0449, 3, len(payload))]))
    tree = {'Bundles2': {'_.index.bin': index, 'test.bundle.bin': bundle(b'pad' + payload)}}
    (target / 'Content.ggpk').write_bytes(make_archive(tree, version))
PY
.cache/goose/storage "$work/split" Data/ItemClasses.datc64 >"$work/span"
printf '%0265d' 0 | tr 0 a | cmp - "$work/span"
truncate -s -1 "$work/split/Bundles2/test.bundle.bin"
if .cache/goose/storage "$work/split" Data/ItemClasses.datc64 >"$work/span" 2>/dev/null; then exit 1; fi
test ! -s "$work/span"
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
