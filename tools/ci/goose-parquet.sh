#!/usr/bin/env bash
# Prefer the system Arrow C++ SDK. An explicit SDK path also works with the reference wheel.
set -euo pipefail
export TMPDIR="$PWD/.cache/goose/tmp"
mkdir -p "$TMPDIR"
plugin=.cache/goose/pypoe-parquet.so
rm -f "$plugin"
if [[ -n ${ARROW_DIR:-} ]]; then
    c++ -std=c++20 -O2 -shared -fPIC -I"$ARROW_DIR/include" goose/tables/parquet.cpp \
        "$ARROW_DIR"/libparquet.so.* "$ARROW_DIR"/libarrow.so.* -Wl,-rpath,"$ARROW_DIR" -o "$plugin"
elif command -v pkg-config >/dev/null && pkg-config --exists arrow parquet; then
    read -ra flags <<<"$(pkg-config --cflags --libs arrow parquet)"
    c++ -std=c++20 -O2 -shared -fPIC goose/tables/parquet.cpp "${flags[@]}" -o "$plugin"
else
    echo 'Skipping optional Parquet adapter (install Arrow and Parquet C++ libraries to enable it).'
fi
