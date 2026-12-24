#!/usr/bin/env bash
set -euo pipefail
# Migration-only comparison. Only the native parser reads the example
# commands here, so no guide command can run as part of generating the cases.
.venv/bin/python - <<'PYTHON'
import json, shlex
from pathlib import Path
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.wiki.poe2.article import ArticleTemplate
from tests.unit.game import test_text
from tests.unit.game.formats.test_translations import TestTranslationResults as translations
from tests.unit.test_cli_contract import _ROUTES
from tests.unit.wiki import test_item_families as family
from tests.unit.wiki.poe2 import test_comparison_fields as comparison
from tests.unit.wiki.poe2 import test_release_models as reports

root = Path('.cache/goose')

def cases(test, parameter):
    return next(m.args[1] for m in test.pytestmark if m.name == 'parametrize' and m.args[0] == parameter)

from tests.unit.wiki.poe2 import test_gem_infobox as gems

with (root/'gem-fields.jsonl').open('w', encoding='utf-8') as out:
    for fields in (gems.flush_fields(), gems.quality_fields(), gems.align_fields(),
                   gems.order_fields(), gems.literal_fields(), gems.sparse_fields(),
                   gems.pipe_fields(), gems.order_fields() | {'rarity_id':'unique','active_skill_name':'Another'}):
        print(json.dumps({'fields':{k:str(v) for k,v in fields.items()},
                          'expected':gems.format_item_infobox(fields)}), file=out)

with (root/'translations.tsv').open('w', encoding='utf-8') as out:
    def vector(tags, values, lines, options):
        slots = []
        for name, value in zip(tags, values, strict=True):
            lo, hi = value if isinstance(value, tuple) else (value, value)
            assert lo == int(lo) and hi == int(hi)
            slots.extend([name, str(int(lo)), str(int(hi))])
        placeholder = options.get('use_placeholder')
        mode = 'custom' if callable(placeholder) else 'default' if placeholder else 'numeric'
        print(' '.join(slots), mode, '|'.join(lines), sep='\t', file=out)
    for tags, values, expected in translations.test_data:
        vector(tags, values, [expected], {})
    for tags, values, expected, _, options, _ in translations.functionality_tests:
        vector(tags, values, expected, options)

from tests.unit.wiki import test_export_context as context
from tests.unit.wiki.poe2 import test_gem_review as review, test_guided_update as guided, test_release as release

with (root/'review.jsonl').open('w', encoding='utf-8') as out:
    def emit(**kw):
        print(json.dumps(kw), file=out)
    emit(article=guided.ITEM.text, reason='')
    for marker, reason in cases(guided.test_ineligible_article_is_not_proposed, ('marker', 'reason')):
        text = guided.ITEM.text
        if marker.startswith('{{'):
            text = marker + text
        elif marker.startswith('|class_id'):
            text = text.replace('|class_id = Bow', marker)
        elif marker.startswith('|release_version'):
            text = text.replace('|release_version = 0.1.0', marker)
        else:
            text = text.replace('}}', marker + '\n}}')
        emit(article=text, reason=reason)
    for key, caps in cases(review.test_gem_field_schema_defines_capabilities, ('key','capabilities')):
        emit(key=key, caps=sum(bit << i for i, bit in enumerate(caps)))
    for change in cases(context.test_malformed_identity_cannot_be_coerced_or_truncated, 'change'):
        emit(identity={'metadata_id':'Metadata/A', **change})
    for after in cases(release.test_invalid_item_ranges_are_not_proposed_even_on_creation, 'after'):
        emit(invalid_range=release._item(after))

from tests.unit.wiki.poe2 import test_catalog as catalog

with (root/'catalog.jsonl').open('w', encoding='utf-8') as out:
    def directory(rows, keys):
        return 'return ' + catalog.literal({'parts':rows, 'keyParts':keys})
    def entry(text, count, reason='', expected=()):
        print(json.dumps(dict(text=text, count=count, reason=reason, expected=sorted(expected))),file=out)
    a,b = 'a'*64, 'b'*64
    for bad in cases(catalog.test_directory_rejects_noncanonical_key_bounds,'bad_bound'):
        entry(directory([[1,a]],[['key',b]]).replace('"key"',bad),1,'shard')
    for bounds in cases(catalog.test_directory_rejects_invalid_row_bounds,'bounds'):
        entry(directory([[bound,a] for bound in bounds],[]),2,'row shards')
    for sep in cases(catalog.test_directory_requires_exact_shard_separators,'separator'):
        entry(directory([[1,a],[2,b]],[]).replace('},{','}'+sep+'{'),2,'shard')
    for bounds in cases(catalog.test_catalog_release_rejects_unsearchable_key_ranges,'bounds'):
        entry(directory([[2,a]],[[bound,b] for bound in bounds]),2,'key shards')
    bounds = ['\x00', '\n', '"', '0', 'A', '\\', '\\000', 'a', '},{', '\x7f', 'Ω', '🔥']
    keys = [(key,catalog.content_digest(key)) for key in bounds]
    entry(directory([[1,a]],keys),1,expected=[a,*(digest for _,digest in keys)])
    import tempfile
    with tempfile.TemporaryDirectory(dir=root) as work:
        draft = catalog.Catalog(Path(work),'1.0',1600)
        dataset = draft.add('Records',catalog.records())
        data = draft.shards[dataset.digest].read_text()
        entry(data,dataset.count,expected=draft.shards.keys()-{dataset.digest})
        entry(data,dataset.count+1,'catalog')
        entry(data.replace('["keyParts"]','["other"]'),dataset.count,'directory')
        spec = catalog.TableSpec([catalog.Field(name='Id',type='ref|string')])
        inline = draft.add_rows('Lookup',spec,[['parts'],['keyParts'],['parts']])
        entry(draft.shards[inline.digest].read_text(),inline.count)

with (root/'removals.jsonl').open('w', encoding='utf-8') as out:
    test = release.test_removal_note_ignores_markup_comments_templates_and_unrelated_removals
    for line, name, accepted in cases(test, ('line','name','accepted')):
        text = ('{{Item|metadata_id=Metadata/Items/Test|class_id=Ring|name=' + name
                + '}}\n==Version history==\n{{Version history table row|0.3.0|\n* ' + line + '\n}}')
        print(json.dumps(dict(article=text, name=name, accepted=accepted)),file=out)

with (root/'articles.jsonl').open('w') as out:
    corpus = cases(comparison.test_projection_and_parser_agree_even_for_ambiguous_values, 'text')
    def article(text, reader):
        try:
            fields, error = reader(text).fields, ''
        except ValueError as exc:
            fields, error = {}, str(exc)
        print(json.dumps(dict(text=text, generated=reader == ArticleTemplate.generated, error=error, fields=fields)), file=out)
    for read in (ArticleTemplate.generated, ArticleTemplate.read):
        for text in corpus:
            article(text, read)
    article('{{Item\n|name = Test\n|class_id = MapFragment\n|notes = [[one|two]]<br>ok\n}}', ArticleTemplate.read)

with (root/'descriptions.tsv').open('w') as out:
    for text, expected, _ in test_text.TestTags.sample_strings:
        print(text, expected, '', sep='\t', file=out)
    for text, expected in cases(test_text.test_literal_text_and_incomplete_descriptions, ('source','expected')):
        print(text, expected, '', sep='\t', file=out)
    for text, message in cases(test_text.test_malformed_markup_raises_with_original_text, ('source','message')):
        print(text, '', message, sep='\t', file=out)
    print('<a:2<b:3>{x}:4>{Z}', '<a attr="4"><b attr="3">x</b>Z</a>', '', sep='\t', file=out)

with (root/'reports.jsonl').open('w') as out:
    report = reports._row(Path('1.0.0.1/run-a'))
    def check(method, row, message=''):
        print(json.dumps(dict(method=method, row=row, message=message)), file=out)
    for method, test in [('preview', reports.test_comparison_report_rejects_malformed_envelopes),
                         ('context', reports.test_comparison_report_rejects_invalid_context)]:
        check(method, report)
        for change, message in cases(test, ('change', 'message')):
            check(method, report | change, message)
    check('settings', report)
    for change in cases(reports.test_comparison_report_rejects_invalid_approval_settings, 'change'):
        check('settings', report | change, 'Approval report has invalid comparison settings.')
    for row, field, message in cases(reports.test_journal_entry_rejects_invalid_typed_fields, ('row', 'attribute', 'message')):
        check(field, row, message)
        check(field, {field: 1 if field in ('page_id', 'revision') else 'ok'})

with (root/'item-selection.tsv').open('w') as out:
    def pair(game, hidden, visible, kind=''):
        print(game, hidden, kind, 1, sep='\t', file=out)
        print(game, visible, kind, 0, sep='\t', file=out)
    for game in (1, 2):
        test = getattr(family, f'test_poe{game}_exclusions_do_not_cover_neighbouring_ids')
        for hidden, visible in cases(test, ('excluded', 'visible')):
            pair(game, hidden, visible)
        prefix = 'MapFragments/VaalFragment1_'
        pair(game, prefix+'4', prefix+'5', 'MapFragment')
        for kind in ('Tool', 'Weapon', 'Utility', 'Reward'):
            prefix = 'Heist/HeistEquipment' + kind
            pair(game, prefix+'Test', prefix+'1')
    for path, kind, hidden in cases(family.test_poe1_cosmetics_are_filtered_by_class_not_folder, ('path','kind','excluded')):
        print(1, path, kind, int(hidden), sep='\t', file=out)

with (root/'guide-cases.tsv').open('w', encoding='utf-8') as out:
    for guide in sorted(Path('docs/guides').glob('*.md')):
        lines = iter(guide.read_text(encoding='utf-8').splitlines())
        for line in lines:
            if not line.startswith('pypoe '):
                continue
            while line.endswith(chr(92)):
                line = line[:-1] + next(lines)
            argv = [DEFAULT_BUILD.value if word == 'BUILD' else word for word in shlex.split(line)]
            assert not any('\t' in word or '\n' in word for word in argv)
            print(*argv, sep='\t', file=out)
with (root/'route-cases.tsv').open('w', encoding='utf-8') as out:
    options = '-h/--help:0 --config --debug:0 -q/--quiet:0 --mem --offline:0 -V/--version:0 --completion'
    for route, flags in {'':options, **_ROUTES}.items():
        print(('pypoe ' + route).rstrip(), ' '.join(sorted(flags.split())), sep='\t', file=out)
import brotli, io
from tests.unit.table_export.test_json import _table_case, BATCH_ROWS

with io.StringIO() as out:
    for compact in (True, False):
        for named in (False, True):
            docs = [_table_case(n, by_name=named)[1] for n in (0, 1, BATCH_ROWS, BATCH_ROWS + 1)]
            style = dict(indent=None if compact else 4, separators=(',', ':') if compact else None)
            for field in ('header', 'virtual_header'):
                print(json.dumps(docs[0][field], **style).replace('\n', '\n        '), file=out)
                print('---', file=out)
            for ascii_only in (False, True):
                content = json.dumps(docs, ensure_ascii=ascii_only, **style)
                print(content, file=out)
                print('---', file=out)
    raw = out.getvalue().encode()
    (root/'json-batches.br').write_bytes(len(raw).to_bytes(4, 'little') + brotli.compress(raw, quality=5))
PYTHON

for fixture in goose/tests/fixtures/json-batches.br goose/release/tests/fixtures/catalog.jsonl goose/tests/fixtures/{articles,gem-fields,removals,reports,review}.jsonl \
               goose/tests/fixtures/{descriptions,guide-cases,item-selection,route-cases,translations}.tsv; do
    cmp "$fixture" ".cache/goose/${fixture##*/}"
done
