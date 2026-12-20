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
coverage json --show-contexts --include="$source_file" -o contexts.json
# Fest 0.1.3 passes pytest-cov's phase suffixes to pytest and counts unknown IDs as kills.
python - "$source_file" <<'PY'
import json
import os
import sys
from pathlib import Path

path = Path("contexts.json")
report = json.loads(path.read_bytes())
contexts = report["files"][sys.argv[1]]["contexts"]
ids = set()
for line, labels in contexts.items():
    tests = {label.rsplit("|", 1)[0] for label in labels if "::" in label}
    contexts[line] = sorted(tests)
    ids.update(tests)
if not ids:
    raise SystemExit("No tests covered the selected module")
path.write_text(json.dumps(report), encoding="utf-8")
os.execv(sys.executable, [sys.executable, "-m", "pytest", "-x", "--no-header", "-q", *sorted(ids)])
PY
fest run --source "$source_file" --coverage-from contexts.json --workers 1 --backend subprocess --seed 42 --progress plain
