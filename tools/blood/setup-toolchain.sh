#!/usr/bin/env bash
# Reproducible Blood 0.0.28 toolchain for this machine: no root, no system installs.
# Downloads the pinned Blood release, Ubuntu 24.04 Clang 18.1.3/lld, Brotli and
# ImageMagick 6 runtime, pyooz Kraken sources, builds libpypoe_codec.a, then
# writes the wrappers tools/blood/blood and tools/blood/clang.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd -P)
cache="$root/.cache/blood-toolchain"
ffi="$cache/ffi"
blood_version=0.0.28
blood_archive="blood-${blood_version}-linux-x86_64.tar.gz"
blood_url="https://github.com/anomalyco/blood/releases/download/v${blood_version}"

mkdir -p "$cache/debs" "$cache/toolchain" "$ffi/debs" "$ffi/sysroot" "$ffi/ooz" "$root/blood/ffi/lib"

if [[ ! -s "$cache/blood" || ! -d "$cache/std-store" ]]; then
    curl -fsSL "$blood_url/$blood_archive" -o "$cache/$blood_archive"
    curl -fsSL "$blood_url/SHA256SUMS.txt" -o "$cache/SHA256SUMS.txt"
    (cd "$cache" && grep "  $blood_archive\$" SHA256SUMS.txt | sha256sum -c -)
    tar -xzf "$cache/$blood_archive" -C "$cache"
fi

if [[ ! -x "$cache/toolchain/usr/lib/llvm-18/bin/clang" ]]; then
    mkdir -p "$cache/apt/lists/partial" "$cache/apt/cache/archives/partial"
    apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" update >/dev/null
    (cd "$cache/debs" && apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" download \
        clang-18 lld-18 libllvm18 libclang-cpp18 libclang1-18 libclang-common-18-dev >/dev/null)
    for deb in "$cache"/debs/*.deb; do dpkg-deb -x "$deb" "$cache/toolchain"; done
fi

# Brotli headers and ImageMagick 6 runtime (DDS + PNG coders) for Blood FFI.
if [[ ! -f "$ffi/sysroot/usr/include/brotli/decode.h" || ! -e "$ffi/sysroot/usr/lib/x86_64-linux-gnu/libMagickWand-6.Q16.so.7" ]]; then
    mkdir -p "$cache/apt/lists/partial" "$cache/apt/cache/archives/partial"
    apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" update >/dev/null 2>&1 || true
    (cd "$ffi/debs" && apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" download \
        libbrotli-dev libmagickwand-6.q16-7t64 libmagickcore-6.q16-7t64 libmagickcore-6.q16-7-extra imagemagick-6-common >/dev/null)
    for deb in "$ffi"/debs/*.deb; do dpkg-deb -x "$deb" "$ffi/sysroot"; done
fi

# pyooz 0.0.8 Kraken/LZNA/BitKnit sources (same checksum as Goose's codec script).
if [[ ! -f "$ffi/ooz/ooz/dep/ooz/kraken.cpp" ]]; then
    version=0.0.8
    sha=98916331773493764483bc6448c9c6166bf2440939abe77cd140509038cc3adf
    archive="$ffi/ooz/pyooz-$version.tar.gz"
    curl -qfsSL "https://files.pythonhosted.org/packages/97/95/025dc21dbfe92855d6ab7b3c960159a682f647f71ac748714f0512695af6/pyooz-$version.tar.gz" -o "$archive"
    echo "$sha  $archive" | sha256sum -c -
    tar -xzf "$archive" -C "$ffi/ooz" --strip-components=1 "pyooz-$version/ooz/dep/ooz"
fi

if [[ ! -s "$root/blood/ffi/lib/libpypoe_codec.a" ]]; then
    # pyooz headers use GCC's _rotl intrinsic, so build this archive with g++.
    mkdir -p "$ffi/obj"
    for src in kraken.cpp lzna.cpp bitknit.cpp; do
        g++ -std=c++17 -O2 -fPIC -DOOZ_BUILD_DLL=1 \
            -I "$ffi/ooz/ooz/dep/ooz/simde" \
            -c "$ffi/ooz/ooz/dep/ooz/$src" -o "$ffi/obj/${src%.cpp}.o"
    done
    g++ -std=c++17 -O2 -fPIC -DOOZ_BUILD_DLL=1 \
        -I "$ffi/ooz/ooz/dep/ooz/simde" -I "$ffi/sysroot/usr/include" \
        -c "$root/blood/ffi/pypoe_codec.cpp" -o "$ffi/obj/pypoe_codec.o"
    ar rcs "$root/blood/ffi/lib/libpypoe_codec.a" \
        "$ffi/obj/pypoe_codec.o" "$ffi/obj/kraken.o" "$ffi/obj/lzna.o" "$ffi/obj/bitknit.o"
fi

mkdir -p "$root/tools/blood"
cat > "$root/tools/blood/clang" <<EOF
#!/bin/sh
# Clang 18.1.3 unpacked under .cache/blood-toolchain, with its shared libraries
# and the unpacked development headers/libraries for pcre2, brotli and Magick.
d="$cache/toolchain"
s="$ffi/sysroot"
g="$root/.cache/goose-toolchain/sysroot"
export CPATH="\$s/usr/include:\$s/usr/include/x86_64-linux-gnu:\$g/usr/include:\$g/usr/include/x86_64-linux-gnu\${CPATH:+:\$CPATH}"
export C_INCLUDE_PATH="\$CPATH"
export LIBRARY_PATH="\$s/usr/lib/x86_64-linux-gnu:\$g/usr/lib/x86_64-linux-gnu\${LIBRARY_PATH:+:\$LIBRARY_PATH}"
export LD_LIBRARY_PATH="\$d/usr/lib/x86_64-linux-gnu:\$s/usr/lib/x86_64-linux-gnu\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
exec "\$d/usr/lib/llvm-18/bin/clang" "\$@"
EOF
cat > "$root/tools/blood/blood" <<EOF
#!/bin/sh
# Run pinned Blood 0.0.28 with the workspace Clang wrapper and unpacked FFI libs.
d="$cache"
export BLOOD_CC="$root/tools/blood/clang"
s="$ffi/sysroot"
g="$root/.cache/goose-toolchain/sysroot"
export CPATH="\$s/usr/include:\$s/usr/include/x86_64-linux-gnu:\$g/usr/include:\$g/usr/include/x86_64-linux-gnu\${CPATH:+:\$CPATH}"
export LIBRARY_PATH="\$s/usr/lib/x86_64-linux-gnu:\$g/usr/lib/x86_64-linux-gnu\${LIBRARY_PATH:+:\$LIBRARY_PATH}"
export LD_LIBRARY_PATH="\$s/usr/lib/x86_64-linux-gnu\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
export MAGICK_HOME="\$s/usr"
export MAGICK_CONFIGURE_PATH="\$s/etc/ImageMagick-6"
export MAGICK_CODER_MODULE_PATH="\$s/usr/lib/x86_64-linux-gnu/ImageMagick-6.9.12/modules-Q16/coders"
export PATH="\$d:\$PATH"
exec "\$d/blood" "\$@"
EOF
chmod +x "$root/tools/blood/clang" "$root/tools/blood/blood"
"$root/tools/blood/blood" --version
"$root/tools/blood/clang" --version | head -1
