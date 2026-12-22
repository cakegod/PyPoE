#!/usr/bin/env bash
# Use the same physical columns as the Python reader. Store only changed layouts.
set -euo pipefail
mkdir -p .cache/goose
out=$(mktemp .cache/goose/schema.XXXXXXXX)
trap 'rm -f "$out"' EXIT
.venv/bin/python - >"$out" <<'PY'
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.poe2 import _LAYOUTS
from pypoe.wiki.poe2.gems.source import _RELATIONS

# Source inspection records raw physical columns and follows just these keys.
# Reject a new relation encoding at build time instead of guessing its meaning.
relations = {}
for game, versions in [(1, [None]), (2, [None, *reversed(_LAYOUTS)])]:
    previous = {}
    for version in versions:
        spec = load() if game == 1 else load_for_poe2_patch(version)
        current = {}
        if game == 2:
            for table, keys in _RELATIONS.items():
                for key in keys:
                    field = spec[table].fields.get(key)
                    if field is None:
                        continue
                    assert field.key and not field.key_id and not field.key_offset, (table, key)
                    assert field.type in {"ref|out", "ref|list|ref|out"}, (table, key, field.type)
                    pair = (table.removesuffix('.dat'), key)
                    target = field.key.removesuffix('.dat')
                    assert relations.setdefault(pair, target) == target, pair
        for table, entry in spec.items():
            tokens = [f'{name}:{field.type}' for name, field in entry.fields.items()]
            assert all(len(token.split()) == 1 and token.count(':') == 1 for token in tokens), table
            current[table] = ' '.join(tokens)
        for table in sorted(current.keys() | previous.keys()):
            if current.get(table) != previous.get(table):
                print(game, '.'.join(map(str, version or ())), table.removesuffix('.dat'), current.get(table, ''), sep='\t')
        previous = current
with open('.cache/goose/gem-relations.tsv', 'w') as archive:
    for (table, key), target in sorted(relations.items()):
        print(table, key, target, sep='\t', file=archive)
PY
mv "$out" .cache/goose/schema.tsv
.venv/bin/python - >.cache/goose/item-rules.tsv <<'PY'
from pathlib import Path
from pypoe.wiki.poe1.item_constants import EXCLUSIONS as POE1
from pypoe.wiki.poe2.item_constants import DRAFT_SUFFIXES, EXCLUSIONS, RULES
from pypoe.wiki.gem_constants import GEM_ITEM_CLASSES, UNCUT_GEM_CLASSES
Path('.cache/goose/poe1-excluded.tsv').write_text('\n'.join(sorted(POE1.ids)))
for kind, keys in [('id', EXCLUSIONS.ids), ('class', EXCLUSIONS.classes), ('gem', GEM_ITEM_CLASSES), ('uncut', UNCUT_GEM_CLASSES)]:
    for key in sorted(keys):
        print(kind, key, sep='\t')
for key, suffix in sorted(DRAFT_SUFFIXES.items()):
    print("local", key, suffix, sep="\t")
for key, suffix in sorted((DRAFT_SUFFIXES | {key: rule.suffix for key, rule in RULES.items()}).items()):
    if suffix is not None:
        print("english", key, suffix or " (Normal)", sep="\t")
for key, pattern in EXCLUSIONS.patterns.items():
    print('pattern', key, pattern.pattern.lower(), sep='\t')
PY

# Catalogue order and column metadata are part of the public JSON contract.
.venv/bin/python - <<'PY'
import json, struct
from pathlib import Path
import brotli
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.poe2 import _LAYOUTS
from pypoe import __version__
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.table_export.json import _header

root = Path('.cache/goose')
(root/'default-build').write_text(DEFAULT_BUILD.value)
(root/'pypoe-version').write_text(__version__)
seen = {}
with (root/'headers.bin').open('wb') as blob, (root/'tables.tsv').open('w') as catalog:
    for game, versions in [(1, [None]), (2, [None, *reversed(_LAYOUTS)])]:
        for version in versions:
            spec = load() if game == 1 else load_for_poe2_patch(version)
            for key, entry in spec.items():
                fields = [entry.fields, entry.virtual_fields]
                headers = [_header(group, by_name=objects) for objects in (False, True) for group in fields]
                raw = b'\0'.join(json.dumps(h, ensure_ascii=False, indent=indent, separators=(',', ': ' if indent else ':')).replace('\n', '\n        ').encode() for indent in [None, 4] for h in headers)
                if raw not in seen:
                    seen[raw] = blob.tell()
                    packed = brotli.compress(raw, quality=3)
                    blob.write(struct.pack('<II', len(raw), len(packed)) + packed)
                print(game, '.'.join(map(str, version or ())), key, seen[raw], sep='\t', file=catalog)
PY
