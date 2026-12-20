#!/usr/bin/env bash
set -euo pipefail
case $1 in
  runtime) flags=(--no-dev) ;;
  tui|parquet) flags=(--no-dev --extra "$1") ;;
  dev) flags=(--only-group dev --only-group mutation) ;;
  *) exit 2 ;;
esac
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
uv export --locked --no-emit-project --no-hashes "${flags[@]}" >"$requirements"
uvx pip-audit@2.10.1 --no-deps --disable-pip -r "$requirements"
