#!/usr/bin/env bash
# Build against the locked optional wheel, without linking libpython.
set -euo pipefail
export TMPDIR="$PWD/.cache/goose/tmp"
mkdir -p "$TMPDIR"
plugin=.cache/goose/pypoe-parquet.so
rm -f "$plugin"
if ! arrow=$(.venv/bin/python -c 'import pyarrow; print(pyarrow.get_library_dirs()[0])' 2>/dev/null); then
    echo 'Skipping optional Parquet adapter (sync the parquet extra to enable it).'
    exit 0
fi
c++ -std=c++20 -O2 -shared -fPIC -I"$arrow/include" goose/parquet.cpp \
    "$arrow"/libparquet.so.* "$arrow"/libarrow.so.* -Wl,-rpath,"$arrow" -o "$plugin"
