#!/usr/bin/env bash
# Invoke with uv run --locked --all-extras bash tools/ci/quality.sh [group].
set -euo pipefail
export SEMGREP_SEND_METRICS=off SEMGREP_ENABLE_VERSION_CHECK=0
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
check_dependencies() {
  deptry pypoe
  MYPYPATH=typings stubtest --ignore-missing-stub --allowlist typings/stubtest.allowlist configobj brotli ooz pyarrow
}
check_workflows() { zizmor --offline .github/workflows; }
check_tests() { pytest -q; }
case ${1:-all} in
  all)
    status=0
    for group in format lint ty basedpyright architecture rules dependencies contracts workflows tests; do
      echo "== $group =="
      bash "$0" "$group" || status=1
    done
    exit "$status" ;;
  format) ruff format --check ;;
  lint)
    ruff check
    ruff check --isolated --preview --select DOC102,DOC202,DOC403
    for hook in check-merge-conflict check-toml check-yaml; do
      pre-commit run "$hook" --all-files
    done ;;
  ty) ty check ;;
  basedpyright) basedpyright ;;
  architecture) lint-imports --no-cache ;;
  rules)
    cp tools/ci/rules.py.txt "$work/rules.py"
    semgrep --test --config .semgrep.yml "$work/rules.py"
    semgrep scan --config .semgrep.yml --error --quiet pypoe tests tools typings PyPoE.py ;;
  dependencies)
    vulture
    check_dependencies ;;
  contracts)
    if [[ -n ${QUALITY_BASE:-} ]]; then
      git archive "$QUALITY_BASE" pypoe | tar -x -C "$work"
      export QUALITY_BASE_DIR=$work
    fi
    pytest -q tests/unit/test_type_boundaries.py tests/unit/test_cli_contract.py tests/unit/game/test_schemas.py tests/integration/test_schema_import_cli.py tests/integration/test_parquet_export.py ;;
  workflows) check_workflows ;;
  pre-push)
    check_dependencies
    check_workflows
    check_tests ;;
  tests) check_tests ;;
  *) echo "Unknown quality group: $1" >&2; exit 2 ;;
esac
