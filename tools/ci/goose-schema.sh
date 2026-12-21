#!/usr/bin/env bash
# Use the same physical columns as the Python reader. Store only changed layouts.
set -euo pipefail
mkdir -p .cache/goose
out=$(mktemp .cache/goose/schema.XXXXXXXX)
trap 'rm -f "$out"' EXIT
.venv/bin/python - >"$out" <<'PY'
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.poe2 import _LAYOUTS

for game, versions in [(1, [None]), (2, [None, *reversed(_LAYOUTS)])]:
    previous = {}
    for version in versions:
        spec = load() if game == 1 else load_for_poe2_patch(version)
        current = {}
        for table, entry in spec.items():
            tokens = [f'{name}:{field.type}' for name, field in entry.fields.items()]
            assert all(len(token.split()) == 1 and token.count(':') == 1 for token in tokens), table
            current[table] = ' '.join(tokens)
        for table in sorted(current.keys() | previous.keys()):
            if current.get(table) != previous.get(table):
                print(game, '.'.join(map(str, version or ())), table.removesuffix('.dat'), current.get(table, ''), sep='\t')
        previous = current
PY
mv "$out" .cache/goose/schema.tsv
