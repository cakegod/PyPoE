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
from pypoe.wiki.poe2.items import ItemsParser
inherent = sorted(k for k, v in ItemsParser._cls_map.items() if ItemsParser._type_inherent_skill in v)
Path('.cache/goose/inherent-classes.tsv').write_text('\t'.join(inherent))
from pypoe.wiki.gem_constants import GEM_ITEM_CLASSES, UNCUT_GEM_CLASSES
with Path('.cache/goose/poe1-excluded.tsv').open('w') as first:
    for key in sorted(POE1.ids | POE1.classes):
        print('id', key, sep='\t', file=first)
    for key, pattern in POE1.patterns.items():
        print('pattern', key, pattern.pattern.lower(), sep='\t', file=first)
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
from pypoe.game.source.builds import DEFAULT_BUILD, DEFAULT_BUILD_POE1
from pypoe.table_export.json import _header

root = Path('.cache/goose')
(root/'default-build').write_text(DEFAULT_BUILD.value)
(root/"default-build1").write_text(DEFAULT_BUILD_POE1.value)
(root/'pypoe-version').write_text(__version__)
seen = {}
with (root/'headers.bin').open('wb') as blob, (root/'tables.tsv').open('w') as catalog, \
     (root/'layout-digests.tsv').open('w', encoding='utf-8') as digests, \
     (root/'schema-keys.tsv').open('w', encoding='utf-8') as keys:
    for game, versions in [(1, [None]), (2, [None, *reversed(_LAYOUTS)])]:
        for version in versions:
            spec = load() if game == 1 else load_for_poe2_patch(version)
            label = '.'.join(map(str, version or ()))
            print(game, label, spec.layout_digest(), sep='\t', file=digests)
            for key, entry in spec.items():
                fields = [entry.fields, entry.virtual_fields]
                headers = [_header(group, by_name=objects) for objects in (False, True) for group in fields]
                raw = b'\0'.join(json.dumps(h, ensure_ascii=False, indent=indent, separators=(',', ': ' if indent else ':')).replace('\n', '\n        ').encode() for indent in [None, 4] for h in headers)
                if raw not in seen:
                    seen[raw] = blob.tell()
                    packed = brotli.compress(raw, quality=3)
                    blob.write(struct.pack('<II', len(raw), len(packed)) + packed)
                print(game, label, key, seen[raw], sep='\t', file=catalog)
                selected = 'Id' if 'Id' in entry.fields else next(iter(entry.columns_unique), '')
                print(game, label, key.removesuffix('.dat'), selected or '-', sep='\t', file=keys)
PY

# Share the CLI vocabulary with the reference build. The native executable
# uses offsets into a single read-only text block, including shell completions.
COLUMNS=80 NO_COLOR=1 .venv/bin/python - <<'PY'
import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from pypoe.cli.commands import command_tree

root = Path('.cache/goose')
data = bytearray()
index = []

def record(path, text, children='', flags='', directories='', required='', local='', summary='', rules=''):
    assert not any(c in value for c in ('\t', '\n') for value in (summary, rules))
    start = len(data)
    data.extend(text.encode('utf-8'))
    index.append('\t'.join((path, children, flags, directories, required, str(start), str(len(data)), local, summary, rules)))

def visit(parser):
    text = parser.format_help()
    actions = parser.actions()
    flags = [opt for arg in actions for opt in arg.option_strings]
    directories = [opt for arg in actions if getattr(arg.type, '__name__', '') == 'output_directory' for opt in arg.option_strings]
    required = [arg.metavar or arg.dest.upper() for arg in actions if arg.required and not arg.option_strings and arg.nargs is None]
    local, rules = [], []
    for arg in actions:
        if isinstance(arg, argparse._SubParsersAction):
            continue
        if parser.prog != 'pypoe' and arg.help == argparse.SUPPRESS and arg.dest in {'help', 'config', 'debug', 'quiet', 'mem', 'offline'}:
            continue
        repeat = isinstance(arg, argparse._AppendAction)
        name = '/'.join(arg.option_strings) or arg.dest
        if repeat:
            name += '[]'
        if arg.nargs is not None:
            name += f':{arg.nargs}' if isinstance(arg.nargs, int) else arg.nargs
        if arg.required and arg.option_strings:
            name += '!'
        local.append(name)
        if arg.option_strings:
            choices = ' '.join(map(str, arg.choices or ()))
            default = '' if arg.default is None or arg.default == argparse.SUPPRESS else str(arg.default)
            for flag in arg.option_strings:
                rules.append('|'.join((flag, choices, default, 'many' if repeat else 'flag' if arg.nargs == 0 else 'one')))
    record(parser.prog, text, ' '.join(parser.children), ' '.join(flags),
           ' '.join(directories), ' '.join(required), ' '.join(sorted(local)),
           ' '.join((parser.description or '').split()), ';'.join(rules))
    for child in parser.children.values():
        visit(child)

visit(command_tree(color=False))
for shell in ('bash', 'zsh', 'fish', 'powershell'):
    stream = StringIO()
    with redirect_stdout(stream):
        try:
            command_tree(color=False).parse_args(['--completion', shell])
        except SystemExit as exc:
            if exc.code != 0:
                raise
    assert stream.getvalue()
    record(shell, stream.getvalue())

(root / 'commands.tsv').write_text('\n'.join(index), encoding='utf-8')
(root / 'commands.bin').write_bytes(data)
PY

# Preserve hand-authored aliases and enums when importing a replacement
# schema. Candidate columns and relationships are resolved by the native CLI.
.venv/bin/python - <<'PY'
from pathlib import Path
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.generator.import_schema import (
    _ENUMS, _TYPE_MAP, VIRTUAL_FIELDS, _common_aliases, _virtual,
)
with Path('.cache/goose/schema-rules.tsv').open('w', encoding='utf-8') as out:
    def emit(*values):
        assert not any('\t' in str(v) or '\n' in str(v) for v in values)
        print(*values, sep='\t', file=out)
    for name, kind in _TYPE_MAP.items():
        emit(0, 'type', name, kind)
    for (table, field), value in _ENUMS.items():
        emit(0, 'enum', table, field, value)
    for game, spec in ((1, load()), (2, load_for_poe2_patch(None))):
        for table in sorted(set(spec) | {k + '.dat' for k in VIRTUAL_FIELDS[game]}):
            old = spec.get(table)
            virtual = dict(old.virtual_fields) if old else {}
            virtual.update((v.name, v) for v in VIRTUAL_FIELDS[game].get(table[:-4], ()))
            for key, value in virtual.items():
                emit(game, table, key, _virtual(value), *value.fields)
            if old:
                for key in old.fields:
                    candidates = list(_common_aliases(key))
                    if key not in virtual and candidates:
                        emit(game, table, key, '-', *candidates)
PY

# Numeric DAT constants, including public aliases and display labels.
.venv/bin/python - >.cache/goose/enums.tsv <<'PY'
from enum import Enum
from pypoe.game.constants import poe1, poe2
for game, constants in enumerate((poe1, poe2), 1):
    for name, enum in sorted(vars(constants).items()):
        if not isinstance(enum, type) or not issubclass(enum, Enum):
            continue
        for member in enum:
            if isinstance(member.value, int):
                label = getattr(member, 'abbr_lower', None)
                if name == 'RARITY':
                    label = member.colour
                print(game, name, member.value, member.name,
                      label or getattr(member, 'name_lower', member.name.lower()), sep='\t')
PY

# Migration-only parity check. Native builds never consume this scratch output.
for asset in goose/data/*; do
    cmp "$asset" ".cache/goose/${asset##*/}"
done
