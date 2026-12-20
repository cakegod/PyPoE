#!/usr/bin/env bash
# Keep the experimental decoder and interpreters out of the developer's environment.
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
codec='git+https://github.com/cakegod/pyooz.git@cfe1ad993fb9747a7c70b8d1d3f8d08a48963e31'
for target in standard free; do
    export UV_PROJECT_ENVIRONMENT=.cache/runtime/$target
    py=$UV_PROJECT_ENVIRONMENT/bin/python
    options=()
    if [[ $target == free ]]; then
        options=(--python "$(cat .python-version)t" --no-install-package brotli)
    fi
    uv sync --locked --no-dev --no-install-package pyooz "${options[@]}"
    uv pip install --no-deps --python "$py" "$codec"
    PYTHON_JIT=0 "$py" -Werror -m tools.runtime_benchmark
    if [[ $target == standard ]]; then
        PYTHON_JIT=1 "$py" -Werror -m tools.runtime_benchmark
    fi
done
