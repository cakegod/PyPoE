#!/usr/bin/env bash
# Fest's subprocess backend rewrites the module. Never run it in the working tree.
set -euo pipefail
source_file=${1:-pypoe/game/formats/table_paths.py}
if (($#)); then shift; fi
if (($# == 0)); then set -- tests/unit/game/formats/test_table_paths.py; fi
case "$source_file" in
  pypoe/*.py) ;;
  *) echo 'Expected a tracked pypoe module' >&2; exit 2 ;;
esac
git ls-files --error-unmatch -- "$source_file" >/dev/null
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git ls-files -z | tar --null -T - -cf - | tar -xf - -C "$work"
cd "$work"
export PYTHONPATH=$work COVERAGE_CORE=ctrace COVERAGE_FILE=$work/.coverage
python -m pytest -q --cov="${source_file%/*}" --cov-context=test --cov-report= "$@"
coverage json --show-contexts -o contexts.json
fest run --source "$source_file" --coverage-from contexts.json --workers 1 --backend subprocess --seed 42 --progress plain
