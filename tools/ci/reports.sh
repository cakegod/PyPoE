#!/usr/bin/env bash
set -euo pipefail
case $1 in
  duplication)
    for tree in pypoe tools tests; do
      npx --yes jscpd@5.4.4 --reporters console,json --output "report/$tree" "$tree"
    done ;;
  dead-code)
    # Full-tree 80% findings already block in the dependency job.
    vulture pypoe --min-confidence 60 --sort-by-size ;;
  maintenance)
    ruff rule --all --output-format json | jq -r '.[] | [.name, .code, (.status | keys[0])] | @tsv'
    ruff check --show-settings pypoe/__init__.py
    ruff check pypoe --isolated --preview --select C901,PLR0912,PLR0913,PLR0914,PLR0915,PLR1702,DOC --config 'lint.mccabe.max-complexity=8' --config 'lint.pylint.max-branches=10' --config 'lint.pylint.max-locals=12' --config 'lint.pylint.max-nested-blocks=3' --output-format concise ;;
  api)
    ref=$(git describe --tags --abbrev=0 HEAD^)
    uvx griffe@2.4.1 check pypoe --against "$ref" --format github ;;
  *) exit 2 ;;
esac
