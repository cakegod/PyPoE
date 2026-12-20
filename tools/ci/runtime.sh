#!/usr/bin/env bash
# Keep experimental interpreters out of the developer's environment.
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export UV_PROJECT_ENVIRONMENT=.cache/runtime/standard
uv sync --locked --no-dev
PYTHON_JIT=0 "$UV_PROJECT_ENVIRONMENT/bin/python" -m tools.runtime_benchmark
PYTHON_JIT=1 "$UV_PROJECT_ENVIRONMENT/bin/python" -m tools.runtime_benchmark

# pyooz doesn't build for 3.15t. This fixture is loose, not compressed.
export UV_PROJECT_ENVIRONMENT=.cache/runtime/free
uv sync --locked --no-dev --python "$(cat .python-version)t" \
    --no-install-package pyooz --no-install-package brotli
"$UV_PROJECT_ENVIRONMENT/bin/python" -m tools.runtime_benchmark
