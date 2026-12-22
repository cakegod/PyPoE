#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d "$PWD/.cache/goose/tables.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
export HOME="$work" TMPDIR="$work" XDG_CONFIG_HOME="$work/config"
cli=.cache/goose/pypoe
ref() { .venv/bin/python -m pypoe --offline table "$@" --quiet; }
run() { "$cli" --offline table "$@" --quiet; }
compare() {
    echo "Checking table $*"
    ref "$@" >"$work/ref"
    run "$@" >"$work/out"
    cmp "$work/ref" "$work/out"
}
reject() {
    if run "$@" >"$work/out" 2>"$work/err"; then echo "Expected failure: $*"; exit 1; fi
    test ! -s "$work/out"
    test -s "$work/err"
}
compare find --game 1
compare find ItemClass
compare find --patch 1.0.0.2.6
one=(--game 1 --data-dir tests/fixtures/minimal_data)
compare export "${one[@]}" itemclasses
compare export "${one[@]}" --compact --objects --virtual-fields --record-length ItemClasses.dat Data/ItemClasses.datc64
compare export "${one[@]}" --all --objects
run export "${one[@]}" ItemClasses --compact -o "$work/new dir/items.json"
ref export "${one[@]}" ItemClasses --compact >"$work/ref"
cmp "$work/ref" "$work/new dir/items.json"
reject export "${one[@]}" Stats ItemClasses
if compgen -G ".pypoe-??????/tables.json" >/dev/null; then echo "Leaked stdout staging file"; exit 1; fi
reject export "${one[@]}" ItemClasses -o "$work/new dir/items.json"
cmp "$work/ref" "$work/new dir/items.json"
reject export "${one[@]}" Data/ItemClasses.datc64 Data/French/ItemClasses.datc64
reject export "${one[@]}" ItemClasses --format parquet --objects --output-dir "$work/bad"
reject export "${one[@]}" ItemClasses --format parquet
root="$work/1.0.0.2.8"
.venv/bin/python - "$root" <<'PY'
import sys
from pathlib import Path
from tests.integration.conftest import _table_writer
from tests.integration.test_dat_export import _float_table
root = Path(sys.argv[1]) / 'Data/Balance'
table = _table_writer(root)
(root/'French').mkdir()
table('ClientStrings', 'QQ36x', ('key', 'text'))
table('French/ClientStrings', 'QQ36x', ('test', 'Épée "\\🌹\n\x7f\x80\u2028\\u1234'))
for name in ['SurgeEffects', 'AttackSkillDamageScalingValues']:
    (root/(name+'.datc64')).write_bytes(_float_table(name, -2.5))
PY
two=(--data-dir "$root" --language French)
compare export "${two[@]}" ClientStrings --ascii --objects
compare export "${two[@]}" ClientStrings SurgeEffects --ascii --objects --compact
compare export "${two[@]}" ClientStrings SurgeEffects
compare export "${two[@]}" AttackSkillDamageScalingValues --ascii --compact
compare export "${two[@]}" AttackSkillDamageScalingValues --ascii --objects --virtual-fields
compare export "${two[@]}" SurgeEffects ClientStrings AttackSkillDamageScalingValues --compact --virtual-fields
reject export "${two[@]}" ClientStrings -o "$root/manifest.json"
test ! -e "$root/manifest.json"
if .venv/bin/python -c 'import pyarrow.parquet' 2>/dev/null; then
    .venv/bin/python - "$root" <<'PY'
import struct, sys
from pathlib import Path
n = 16385
rows = struct.pack('<Q8xif', 0, 1, 0.1) * n
(Path(sys.argv[1])/'Data/Balance/AttackSkillDamageScalingValues.datc64').write_bytes(
    struct.pack('<I', n) + rows + b'\xbb'*8)
PY
    compare export "${two[@]}" AttackSkillDamageScalingValues --compact
    for game in one two; do
        if [[ $game == one ]]; then args=("${one[@]}" ItemClasses); else args=("${two[@]}" ClientStrings SurgeEffects AttackSkillDamageScalingValues); fi
        ref export "${args[@]}" --format parquet --output-dir "$work/arrow-$game"
        run export "${args[@]}" --format parquet --output-dir "$work/goose-$game"
        .venv/bin/python - "$work/arrow-$game" "$work/goose-$game" <<'PY'
from pathlib import Path
import sys
import pyarrow.parquet as pq
ref, actual = map(Path, sys.argv[1:])
assert sorted(p.name for p in ref.iterdir()) == sorted(p.name for p in actual.iterdir())
for file in ref.iterdir():
    a, b = pq.read_table(file), pq.read_table(actual/file.name)
    assert a.schema == b.schema and a.equals(b), file.name
    if a.num_rows > 16384:
        assert pq.ParquetFile(actual/file.name).num_row_groups == 2
PY
    done
fi
printf '\000\000\200\177' | dd of="$root/Data/Balance/AttackSkillDamageScalingValues.datc64" bs=1 seek=48 conv=notrunc status=none
reject export "${two[@]}" AttackSkillDamageScalingValues
grep -q 'row 1, column Scaling' "$work/err"
truncate -s 7 "$root/Data/Balance/SurgeEffects.datc64"
reject export "${two[@]}" ClientStrings SurgeEffects -o "$work/fail.json"
test ! -e "$work/fail.json"
if compgen -G "$work/.pypoe-??????" >/dev/null; then echo "Leaked temporary export"; exit 1; fi
# An index entry with a missing bundle is not an absent optional schema table.
.venv/bin/python - "$work/partial" <<'PY'
import sys
from pathlib import Path
from tests.unit.game.storage.examples import make_raw_index
from tests.integration.fixtures import bundle
root = Path(sys.argv[1])
(root/'Bundles2').mkdir(parents=True)
(root/'Data').mkdir()
(root/'Data/Stats.datc64').write_bytes(bytes(4) + b'\xbb'*8)
index = make_raw_index([(0xA6871C8FFA4A0449, 0, 100)])
(root/'Bundles2/_.index.bin').write_bytes(bundle(index))
PY
reject export --game 1 --data-dir "$work/partial" --all
grep -qi bundle "$work/err"
