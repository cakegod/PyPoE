#!/usr/bin/env bash
# Build all Blood native FFI artifacts from source, rootless.
#
# Inputs are unpacked under .cache by tools/blood/setup-toolchain.sh:
#   .cache/blood-toolchain/ffi/{ooz,sysroot}   pyooz Kraken sources + Brotli/ImageMagick
#   .cache/blood-ffi/arrow/sysroot             Arrow/Parquet SDK and runtime libraries
#
# Outputs (ignored build artifacts under blood/ffi/lib):
#   libpypoe_codec.a     pyooz Kraken/LZNA/BitKnit + Brotli bridge
#   libpypoe_tables.a    POSIX staging + dlopen Parquet bridge
#   pypoe_parquet.so     Arrow/Parquet writer plugin
#   arrow/               private copy of the plugin's Arrow runtime (RPATH is $ORIGIN/arrow)
#
# dds_codec.c and texture_codec.c are compiled by the Blood package build itself
# (see blood/package.blood); this script also compile-checks them with the pinned
# Clang so FFI breakage is caught before a Blood build starts.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd -P)
ffi="$root/.cache/blood-toolchain/ffi"
arrow="$root/.cache/blood-ffi/arrow"
arrow_sys="$arrow/sysroot"
arrow_lib="$arrow_sys/usr/lib/x86_64-linux-gnu"
libdir="$root/blood/ffi/lib"
obj="$ffi/obj"
force=0
[[ "${1:-}" == "--force" ]] && force=1

mkdir -p "$obj" "$libdir"

require_file() {
    if [[ ! -f "$1" ]]; then
        echo "build-ffi: missing $1; run tools/blood/setup-toolchain.sh first" >&2
        exit 1
    fi
}

require_file "$ffi/ooz/ooz/dep/ooz/kraken.cpp"
require_file "$ffi/ooz/ooz/dep/ooz/lzna.cpp"
require_file "$ffi/ooz/ooz/dep/ooz/bitknit.cpp"
require_file "$ffi/sysroot/usr/include/brotli/decode.h"
require_file "$root/blood/ffi/pypoe_codec.cpp"
require_file "$root/blood/ffi/table_io.cpp"
require_file "$arrow_sys/usr/include/arrow/api.h"
require_file "$arrow_lib/libarrow.so.1601"
require_file "$arrow_lib/libparquet.so.1601"

stale() {
    local out=$1; shift
    [[ ! -s "$out" ]] && return 0
    local src
    for src in "$@"; do
        [[ "$src" -nt "$out" ]] && return 0
    done
    return 1
}

if [[ "$force" == 1 ]] || stale "$libdir/libpypoe_codec.a" \
    "$root/blood/ffi/pypoe_codec.cpp" \
    "$ffi/ooz/ooz/dep/ooz/kraken.cpp" "$ffi/ooz/ooz/dep/ooz/lzna.cpp" "$ffi/ooz/ooz/dep/ooz/bitknit.cpp"; then
    # pyooz headers use GCC's _rotl intrinsic, so build this archive with g++.
    for src in kraken.cpp lzna.cpp bitknit.cpp; do
        g++ -std=c++17 -O2 -fPIC -DOOZ_BUILD_DLL=1 \
            -I "$ffi/ooz/ooz/dep/ooz/simde" \
            -c "$ffi/ooz/ooz/dep/ooz/$src" -o "$obj/${src%.cpp}.o"
    done
    g++ -std=c++17 -O2 -fPIC -DOOZ_BUILD_DLL=1 \
        -I "$ffi/ooz/ooz/dep/ooz/simde" -I "$ffi/sysroot/usr/include" \
        -c "$root/blood/ffi/pypoe_codec.cpp" -o "$obj/pypoe_codec.o"
    ar rcs "$libdir/libpypoe_codec.a" \
        "$obj/pypoe_codec.o" "$obj/kraken.o" "$obj/lzna.o" "$obj/bitknit.o"
fi

# The plugin keeps its Arrow runtime beside itself: the ignored blood/ffi/lib
# tree can be moved as one unit and needs no workspace-absolute RPATH or
# LD_LIBRARY_PATH to locate Arrow.
bundle_arrow_runtime() {
    local plugin=$1 dest="$libdir/arrow"
    rm -rf "$dest"
    mkdir -p "$dest"
    LD_LIBRARY_PATH="$arrow_lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ldd "$plugin" \
        | awk '{ for (i = 1; i <= NF; i++) { if ($i == "=>") { print $(i + 1); break } if ($i ~ /^\//) { print $i; break } } }' \
        | sort -u \
        | while IFS= read -r lib; do
            [[ "$lib" == "$arrow_lib"/* ]] || continue
            [[ -f "$lib" ]] || continue
            cp -L "$lib" "$dest/"
        done
}

if [[ "$force" == 1 ]] || stale "$libdir/libpypoe_tables.a" "$root/blood/ffi/table_io.cpp" \
    || stale "$libdir/pypoe_parquet.so" "$root/blood/ffi/table_io.cpp" \
    || [[ ! -s "$libdir/arrow/libarrow.so.1601" || ! -s "$libdir/arrow/libparquet.so.1601" ]]; then
    g++ -std=c++20 -O2 -fPIC -I "$arrow_sys/usr/include" -DPYPOE_ARROW_WRITER \
        -shared "$root/blood/ffi/table_io.cpp" \
        "$arrow_lib/libparquet.so.1601" "$arrow_lib/libarrow.so.1601" \
        -Wl,--disable-new-dtags -Wl,-rpath,'$ORIGIN/arrow' \
        -o "$libdir/pypoe_parquet.so"
    g++ -std=c++20 -O2 -fPIC \
        -c "$root/blood/ffi/table_io.cpp" -o "$obj/table_io.o"
    ar rcs "$libdir/libpypoe_tables.a" "$obj/table_io.o"
    bundle_arrow_runtime "$libdir/pypoe_parquet.so"
fi

# Verify the plugin resolves its bundled Arrow runtime with no extra environment.
if ! env -u LD_LIBRARY_PATH ldd "$libdir/pypoe_parquet.so" | grep -q "not found"; then
    :
else
    echo "build-ffi: pypoe_parquet.so has unresolved shared libraries" >&2
    env -u LD_LIBRARY_PATH ldd "$libdir/pypoe_parquet.so" >&2
    exit 1
fi

clang_bin="$root/.cache/blood-toolchain/toolchain/usr/lib/llvm-18/bin/clang"
if [[ -x "$clang_bin" ]]; then
    LD_LIBRARY_PATH="$root/.cache/blood-toolchain/toolchain/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
        "$clang_bin" -std=c11 -Wall -Wextra -I "$root/blood/ffi" \
        -c "$root/blood/ffi/dds_codec.c" -o "$obj/dds_codec.o"
    LD_LIBRARY_PATH="$root/.cache/blood-toolchain/toolchain/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
        "$clang_bin" -std=c11 -Wall -Wextra -I "$root/blood/ffi" \
        -c "$root/blood/ffi/texture_codec.c" -o "$obj/texture_codec.o"
fi

echo "build-ffi: built $libdir/libpypoe_codec.a, libpypoe_tables.a, pypoe_parquet.so (+ arrow runtime)"
