#!/usr/bin/env bash
set -euo pipefail
# Share test inputs with pytest. Only the native parser reads the example
# commands here, so no guide command can run as part of generating the cases.
.venv/bin/python - <<'PYTHON'
import shlex
from pathlib import Path
from pypoe.game.source.builds import DEFAULT_BUILD
from tests.unit.test_cli_contract import _ROUTES

root = Path('.cache/goose')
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
PYTHON

run_test() {
    if [[ $test == goose/tests/tables.goose ]]; then
        local -a table=(.cache/goose/pypoe --offline table export --quiet --game 1
            --data-dir tests/fixtures/minimal_data ItemClasses --objects --record-length)
        "${table[@]}" | "$@"
        "${table[@]}" --compact | "$@" --compact
    elif [[ $test == goose/tests/unique.goose ]]; then
        .cache/goose/pypoe --offline unique export Widowhail | "$@"
    else
        "$@"
    fi
}

for test in goose/tests/*.goose; do
    echo "Testing $test"
    tools/goose check "$test" --offline
    run_test tools/goose run --offline --debug "$test" --
    exe=".cache/goose/$(basename "$test" .goose)"
    tools/goose build "$test" --offline -o "$exe"
    run_test "$exe"
done
